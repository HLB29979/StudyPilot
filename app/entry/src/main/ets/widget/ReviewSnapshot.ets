import { formBindingData, formProvider } from '@kit.FormKit';
import { relationalStore } from '@kit.ArkData';
import { pad2, reviewTitle } from '../common/Utils';

export const FORM_NAME: string = 'StudyPilotReview';

class CardData {
  day: string = '';
  total: string = '0';
  lead: string = '今天没有待办';
  detail: string = '轻触安排下一次复习';
  overdue: string = '';
}

export function placeholder(): formBindingData.FormBindingData {
  const data = new CardData();
  data.total = '–';
  data.lead = '打开复习日历';
  data.detail = '查看学习安排';
  return formBindingData.createFormBindingData(data);
}

export async function snapshot(store: relationalStore.RdbStore): Promise<formBindingData.FormBindingData> {
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1).getTime();
  const data = new CardData();
  data.day = pad2(now.getMonth() + 1) + '/' + pad2(now.getDate());
  // The first pending task is shown even when today's list is empty.
  const rows = await store.querySql(
    `SELECT t.dueAt, COALESCE(NULLIF(TRIM(t.note), ''), k.name, '知识点复习') AS title, COALESCE(t.remoteId, '')
     FROM review_task t LEFT JOIN knowledge_point k ON k.id=t.knowledgePointId
     ORDER BY t.dueAt, t.id`);
  try {
    let today = 0;
    let late = 0;
    while (rows.goToNextRow()) {
      const time = rows.getLong(0);
      if (today + late === 0) {
        const d = new Date(time);
        const date = time < start ? '逾期 ' : time < end ? '今天 ' : pad2(d.getMonth()+1) + '/' + pad2(d.getDate()) + ' ';
        data.lead = date + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
        data.detail = reviewTitle(rows.getString(2), rows.getString(1)).slice(0, 42);
      }
      if (time >= end) break;
      if (time < start) late++;
      else today++;
    }
    data.total = String(today);
    if (late > 0) data.overdue = String(late) + ' 逾期';
  } finally {
    rows.close();
  }
  return formBindingData.createFormBindingData(data);
}

export async function refreshCards(store: relationalStore.RdbStore): Promise<void> {
  const forms = await formProvider.getPublishedRunningFormInfos();
  for (const form of forms) {
    if (form.formName === FORM_NAME) {
      try {
        await formProvider.updateForm(form.formId, await snapshot(store));
      } catch (_) {
        console.warn('Review card unavailable');
      }
    }
  }
}
