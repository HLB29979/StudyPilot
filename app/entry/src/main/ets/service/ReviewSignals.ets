import { common } from '@kit.AbilityKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { relationalStore } from '@kit.ArkData';
import { notificationManager } from '@kit.NotificationKit';
import { reminderAgentManager as agent } from '@kit.BackgroundTasksKit';
import { getStore, getMeta, setMeta, getReviewTasks } from '../database/AppDatabase';
import { refreshCards } from '../widget/ReviewSnapshot';

const ENABLED = 'reviewNotifyEnabled';
const MAX_SCHEDULED = 20;
const PREFIX = 300000000;
let bound: relationalStore.RdbStore | undefined = undefined;
let pending: number = -1;
let work: Promise<void> = Promise.resolve();

function onTablesChanged(changes: Array<relationalStore.ChangeInfo>): void {
  if (changes.some((change: relationalStore.ChangeInfo) => change.table === 'review_task')) {
    queueRefresh();
  }
}

export function startReviewSignals(): void {
  const store = getStore();
  if (store !== bound) {
    try {
      store.on('dataChange', relationalStore.SubscribeType.SUBSCRIBE_TYPE_LOCAL_DETAILS, onTablesChanged);
      bound = store;
    } catch (_) {
      console.warn('Local review change observer unavailable');
    }
  }
  queueRefresh();
}

export function queueRefresh(): void {
  if (pending >= 0) clearTimeout(pending);
  pending = setTimeout(() => {
    pending = -1;
    refreshReviewSignals();
  }, 200);
}

export async function setNotifications(context: common.UIAbilityContext, enable: boolean): Promise<void> {
  if (enable && !(await notificationManager.isNotificationEnabled())) {
    await notificationManager.requestEnableNotification(context);
    if (!(await notificationManager.isNotificationEnabled())) throw new Error('通知权限未开启');
  }
  // 与后台刷新共用串行队列，成功排程后才提交开关状态。
  work = work.then(async () => {
    let previous: boolean;
    try {
      previous = await getMeta(ENABLED) === '1';
    } catch (_) {
      AppStorage.setOrCreate('reviewNotifyHint', '本机提醒设置读取失败，请稍后重试。');
      return;
    }
    try {
      const hint = await reconcile(enable);
      await setMeta(ENABLED, enable ? '1' : '0');
      AppStorage.setOrCreate('reviewNotify', enable);
      AppStorage.setOrCreate('reviewNotifyHint', hint);
    } catch (err) {
      let hint = reminderFailure((err as BusinessError).code);
      if (enable && !previous) {
        // 首次开启可能在发布到一半时耗尽系统配额，撤回本应用已发布的时段。
        try {
          await reconcile(false);
        } catch (_) {
          hint += ' 部分已排提醒可能仍有效，请检查系统设置。';
        }
      }
      AppStorage.setOrCreate('reviewNotify', previous);
      AppStorage.setOrCreate('reviewNotifyHint', hint);
    }
  });
  await work;
}

function reminderFailure(code: number): string {
  if (code === 1700002) {
    return '系统代理提醒额度不足或未获授权（1700002）。请检查应用的代理提醒权限和可用额度。';
  }
  if (code === 1700001) return '系统通知已关闭，请在系统设置中允许学舟发送通知。';
  if (code === 201) return '应用缺少系统代理提醒权限，请检查安装包的权限配置。';
  if (code === 401) return '系统未接受提醒参数，请检查任务日期和时间。';
  return '复习提醒更新失败，请稍后重试。' + (code ? '（' + code + '）' : '');
}

function calendar(minute: number, count: number): agent.ReminderRequestCalendar {
  const d = new Date(minute * 60000);
  const params: Record<string, Object> = { 'studyRoute': 'review' };
  return {
    reminderType: agent.ReminderType.REMINDER_TYPE_CALENDAR,
    dateTime: {
      year: d.getFullYear(), month: d.getMonth() + 1, day: d.getDate(),
      hour: d.getHours(), minute: d.getMinutes(), second: 0
    },
    title: '学舟 · 复习时间到了',
    content: '有 ' + count + ' 项复习任务，轻触查看复习日历。',
    notificationId: PREFIX + minute,
    ringDuration: 0,
    slotType: notificationManager.SlotType.SERVICE_INFORMATION,
    tapDismissed: true,
    wantAgent: { pkgName: 'com.studypilot.app', abilityName: 'EntryAbility', parameters: params }
  };
}

async function reconcile(enabled: boolean): Promise<string> {
  const agenda = new Map<number, number>();
  if (enabled) {
    const tasks = await getReviewTasks();
    for (const task of tasks) {
      const minute = Math.floor(task.dueAt / 60000);
      if (minute * 60000 <= Date.now()) continue;
      agenda.set(minute, (agenda.get(minute) ?? 0) + 1);
    }
  }
  const minutes = Array.from(agenda.keys()).sort((a: number, b: number) => a - b).slice(0, MAX_SCHEDULED);
  const keep = new Set<number>();
  const existing = await agent.getAllValidReminders();
  for (const info of existing) {
    const id = info.reminderReq.notificationId ?? 0;
    if (id < PREFIX || id >= PREFIX + 100000000) continue;
    const minute = id - PREFIX;
    if (minutes.includes(minute) && !keep.has(minute)) {
      const req = calendar(minute, agenda.get(minute) ?? 1);
      if (req.content !== info.reminderReq.content) {
        await agent.updateReminder(info.reminderId, req);
      }
      keep.add(minute);
    } else {
      await agent.cancelReminder(info.reminderId);
    }
  }
  if (!enabled) return '已关闭，已取消本机的复习提醒。';
  for (const minute of minutes) {
    if (!keep.has(minute)) {
      await agent.publishReminder(calendar(minute, agenda.get(minute) ?? 1));
    }
  }
  if (minutes.length === 0) return '已开启。新建未来的任务后会自动安排提醒。';
  return '已安排 ' + minutes.length + ' 个时段' +
    (agenda.size > MAX_SCHEDULED ? '，其余时段在下次打开学舟时补排。' : '，同一分钟的任务合并提醒。');
}

export function refreshReviewSignals(): Promise<void> {
  // Serialize refreshes so simultaneous edits cannot publish duplicate reminders.
  work = work.then(async () => {
    try {
      await refreshCards(getStore());
    } catch (_) {
      console.warn('Desktop form service unavailable');
    }
    try {
      const enabled = await getMeta(ENABLED) === '1';
      AppStorage.setOrCreate('reviewNotify', enabled);
      // 保留上次手动开启失败的提示。后台只检查授权，不弹窗。
      if (!enabled) return;
      const hint = await notificationManager.isNotificationEnabled() ?
        await reconcile(true) : reminderFailure(1700001);
      AppStorage.setOrCreate('reviewNotifyHint', hint);
    } catch (err) {
      AppStorage.setOrCreate('reviewNotifyHint', reminderFailure((err as BusinessError).code));
    }
  });
  return work;
}
