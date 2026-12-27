import { SourceRef } from '../model/Knowledge';
import { KnowledgePoint } from '../model/Entities';
import { getSubjectRemoteId } from '../database/AppDatabase';
import { pointSources } from './StudyDocuments';
import { ApiClient } from './ApiClient';

export async function showKnowledge(kp: KnowledgePoint, start?: () => void): Promise<void> {
  const sources = await pointSources(kp);
  const course = await getSubjectRemoteId(kp.subjectId);
  showPoint(course, kp.name, kp.description, sources, start);
}

export function showPoint(course: string, title: string, description: string, refs: SourceRef[],
  start?: () => void): void {
  const buttons: AlertDialogButtonOptions[] = [];
  if (start) buttons.push({ value: '去练习', action: start });
  if (refs.length) buttons.push({ value: '查看来源', action: () => { readSource(course, refs, 0); } });
  buttons.push({ value: '关闭', action: () => {} });
  const origin = refs.length ? '\n\n来源共 ' + refs.length + ' 处\n' + refs[0].material_name +
    ' · ' + refs[0].location_label + '\n' + refs[0].excerpt : '';
  AlertDialog.show({ title: title, message: (description || '暂无要点') + origin, buttons: buttons });
}

async function readSource(course: string, refs: SourceRef[], index: number): Promise<void> {
  const ref = refs[index];
  let content = ref.excerpt;
  try {
    content = await ApiClient.readSource(course, ref.segment_id);
  } catch (_) {
    content = '暂时无法读取原文，以下为已缓存的摘录。\n\n' + ref.excerpt;
  }
  const buttons: AlertDialogButtonOptions[] = [];
  if (index > 0) buttons.push({ value: '上一处', action: () => { readSource(course, refs, index - 1); } });
  if (index + 1 < refs.length) buttons.push({ value: '下一处', action: () => { readSource(course, refs, index + 1); } });
  buttons.push({ value: '关闭', action: () => {} });
  AlertDialog.show({
    title: '资料来源 ' + (index + 1) + '/' + refs.length,
    message: ref.material_name + ' · ' + ref.location_label + '\n\n' + content, buttons: buttons
  });
}
