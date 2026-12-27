import { abilityAccessCtrl, AbilityConstant, common, Permissions, wantConstant, Want } from '@kit.AbilityKit';
import { distributedDataObject } from '@kit.ArkData';
import { getMeta, setMeta, getSubjectByRemoteId } from '../database/AppDatabase';
import { currentRemoteId, setCurrentCourse, syncStudyData } from './RemoteSync';

const SETTING = 'studyContinuation';
const PERMISSION: Permissions = 'ohos.permission.DISTRIBUTED_DATASYNC';

// The distributed object contains only the navigation position. Never save course
// content, learner responses, server credentials or local database IDs in it.
class ViewPosition {
  page: number = 0;
  index: number = 0;
  day: number = 0;
}

class PositionSource {
  position: string | undefined = undefined;
}

interface PositionObject extends distributedDataObject.DataObject {
  position: string | undefined;
}

export class PaperDraft {
  course: string = '';
  localName: string = '';
  keys: string[] = [];
  answers: string[] = [];
  spent: number[] = [];
  mode: number = 0;
  minutes: number = 0;
  finishAt: number = 0;
  index: number = 0;
  attempt: string = '';
}

let readPaper: (() => PaperDraft | undefined) | undefined = undefined;
let arrivedPaper: PaperDraft | undefined = undefined;

export function trackPaper(reader?: () => PaperDraft | undefined): void {
  readPaper = reader;
}

export function takePaper(): PaperDraft | undefined {
  const paper = arrivedPaper;
  arrivedPaper = undefined;
  return paper;
}

export function showReview(): void {
  if (readPaper && readPaper()) {
    AppStorage.setOrCreate('studyMessage', '练习尚未交卷，请完成后打开复习计划。');
    return;
  }
  AppStorage.setOrCreate('calendarDay', 0);
  AppStorage.setOrCreate('studyPage', 8);
  AppStorage.setOrCreate('arrival', Date.now());
}

function granted(context: common.UIAbilityContext): boolean {
  const token = context.applicationInfo.accessTokenId;
  return abilityAccessCtrl.createAtManager().checkAccessTokenSync(token, PERMISSION) === 0;
}

export async function configureContinuation(context: common.UIAbilityContext, enable?: boolean): Promise<void> {
  if (enable === true && !granted(context)) {
    const result = await abilityAccessCtrl.createAtManager().requestPermissionsFromUser(context, [PERMISSION]);
    if (result.authResults[0] !== 0) throw new Error('请允许“多设备协同”权限。');
  }
  const active = (enable ?? (await getMeta(SETTING) === '1')) && granted(context);
  if (enable === false) await setMeta(SETTING, '0');
  AppStorage.setOrCreate('handoffEnabled', false);
  await context.setMissionContinueState(active ? AbilityConstant.ContinueState.ACTIVE : AbilityConstant.ContinueState.INACTIVE);
  if (active && enable === true) await setMeta(SETTING, '1');
  AppStorage.setOrCreate('handoffEnabled', active);
}

async function sendPosition(context: common.UIAbilityContext, target: string, pos: ViewPosition): Promise<string> {
  const src = new PositionSource();
  src.position = JSON.stringify(pos);
  const object = distributedDataObject.create(context, src);
  const session = distributedDataObject.genSessionId();
  await object.setSessionId(session);
  try {
    await object.save(target);
    return session;
  } finally {
    await object.setSessionId();
  }
}

async function receivePosition(context: common.UIAbilityContext, session: string): Promise<ViewPosition> {
  const obj = distributedDataObject.create(context, new PositionSource()) as PositionObject;
  try {
    const raw = await new Promise<string>((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('接续位置获取超时')), 3500);
      const receive = (): void => {
        if (obj.position) {
          clearTimeout(timer);
          resolve(obj.position);
        }
      };
      obj.on('status', (_id: string, _device: string, status: string) => {
        if (status === 'restored') receive();
      });
      obj.on('change', receive);
      obj.setSessionId(session).then(receive).catch(() => {
        clearTimeout(timer);
        reject(new Error('无法接收设备状态'));
      });
    });
    return JSON.parse(raw) as ViewPosition;
  } finally {
    obj.off('status');
    obj.off('change');
    await obj.setSessionId();
  }
}

export async function continueStudy(context: common.UIAbilityContext,
  params: Record<string, Object>): Promise<AbilityConstant.OnContinueResult> {
  if (!AppStorage.get<boolean>('handoffEnabled') || !granted(context)) return AbilityConstant.OnContinueResult.REJECT;
  const pos = new ViewPosition();
  pos.page = AppStorage.get<number>('studyPage') ?? 0;
  pos.day = AppStorage.get<number>('calendarDay') ?? 0;
  const draft = pos.page === 4 && readPaper ? readPaper() : undefined;
  if (draft) pos.index = draft.index;
  const text = draft ? JSON.stringify(draft) : '';
  if (text.length > 24000) return AbilityConstant.OnContinueResult.REJECT;
  params[wantConstant.Params.SUPPORT_CONTINUE_PAGE_STACK_KEY] = false;
  // 保留未计时练习作为接收失败时的退路。计时考试只留一个自动交卷计时器。
  if (draft && draft.mode === 0) params[wantConstant.Params.SUPPORT_CONTINUE_SOURCE_EXIT_KEY] = false;
  params['studyCourse'] = draft ? draft.course : currentRemoteId();
  params['studyDraft'] = text;
  params['studyPosition'] = JSON.stringify(pos);
  try {
    const target = params['targetDevice'] as string;
    if (target) params['studySession'] = await sendPosition(context, target, pos);
  } catch (_) {
    // A small position snapshot also travels via the system continuation Want.
    console.warn('Using the continuation position snapshot');
  }
  return AbilityConstant.OnContinueResult.AGREE;
}

function ensureCanResume(context: common.UIAbilityContext): void {
  if (readPaper && readPaper()) throw new Error('当前设备有未交卷练习，已保留本机进度。');
  if (!AppStorage.get<boolean>('handoffEnabled') || !granted(context)) {
    throw new Error('请先在两台设备开启跨设备接续，再从原设备接续。');
  }
}

export async function resumeStudy(context: common.UIAbilityContext, want: Want): Promise<void> {
  ensureCanResume(context);
  const params = want.parameters;
  if (!params || typeof params['studyPosition'] !== 'string') return;
  let pos = JSON.parse(params['studyPosition'] as string) as ViewPosition;
  const session = params['studySession'] as string;
  if (session) {
    try {
      pos = await receivePosition(context, session);
    } catch (_) {
      console.warn('Using the system position snapshot');
    }
  }
  const page = pos.page;
  if (!Number.isInteger(page) || page < 0 || page > 9 || !Number.isInteger(pos.index) ||
    !Number.isFinite(pos.day)) throw new Error('接续页面无效');
  const course = params['studyCourse'] as string;
  const text = params['studyDraft'] as string;
  let draft: PaperDraft | undefined = undefined;
  if (page === 4 && text) {
    draft = JSON.parse(text) as PaperDraft;
    if (draft.course !== course || !draft.attempt || !Array.isArray(draft.keys) || !draft.keys.length ||
      draft.keys.length > 200 || !Array.isArray(draft.answers) || !Array.isArray(draft.spent) ||
      draft.answers.length !== draft.keys.length || draft.spent.length !== draft.keys.length ||
      (draft.mode !== 0 && draft.mode !== 1) || (draft.mode === 1 && !Number.isFinite(draft.finishAt))) {
      throw new Error('接续的练习数据不完整');
    }
    draft.index = Math.max(0, Math.min(pos.index, draft.keys.length - 1));
  }
  if (course) {
    await syncStudyData(course);
    const local = await getSubjectByRemoteId(course);
    if (!local) throw new Error('课程尚未同步');
    // 用户在联网期间可能已关闭接续或在本机开了一份新试卷。
    ensureCanResume(context);
    if (!draft) setCurrentCourse(local.id, course, local.name);
  } else {
    ensureCanResume(context);
  }
  arrivedPaper = draft;
  AppStorage.setOrCreate('calendarDay', pos.day);
  AppStorage.setOrCreate('studyPage', page);
  AppStorage.setOrCreate('arrival', Date.now());
  if (!draft) AppStorage.setOrCreate('studyMessage', '已接续学习进度');
}
