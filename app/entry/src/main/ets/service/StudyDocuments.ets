import { getMeta, getSubjectRemoteId } from '../database/AppDatabase';
import { KnowledgePoint, Question, ReviewTask } from '../model/Entities';
import { KnowledgeGraph, KnowledgePoint as RemotePoint, SourceRef } from '../model/Knowledge';
import { dateFull } from '../common/Utils';

export async function cachedGraph(course: string): Promise<KnowledgeGraph | undefined> {
  if (!course) return undefined;
  const raw = await getMeta('graph:' + course);
  return raw ? JSON.parse(raw) as KnowledgeGraph : undefined;
}

export async function pointSources(kp: KnowledgePoint): Promise<SourceRef[]> {
  if (!kp.remoteId) return [];
  const graph = await cachedGraph(await getSubjectRemoteId(kp.subjectId));
  return graph?.knowledge_points.find((item: RemotePoint) => item.id === kp.remoteId)?.sources ?? [];
}

export async function outline(points: KnowledgePoint[]): Promise<string> {
  if (!points.length) return '';
  const graph = await cachedGraph(await getSubjectRemoteId(points[0].subjectId));
  const lines: string[] = [];
  const names = new Map<string, string>();
  for (let i = 0; i < points.length; i++) {
    const kp = points[i];
    names.set(kp.remoteId, kp.name);
    lines.push('## ' + (i + 1) + '. ' + kp.name, kp.description || '暂无说明');
    const remote = graph?.knowledge_points.find((item: RemotePoint) => item.id === kp.remoteId);
    if (remote) {
      for (const ref of remote.sources) lines.push('- 来源 ' + ref.material_name + ' · ' + ref.location_label);
    }
    lines.push('');
  }
  if (graph && graph.relations.length) {
    lines.push('## 知识点关系');
    for (const link of graph.relations) {
      const label = link.type === 'composition' ? '组成' : link.type === 'error' ? '易错' : '前置';
      lines.push('- ' + (names.get(link.source) ?? link.source) + ' → ' +
        (names.get(link.target) ?? link.target) + '（' + label + '）');
    }
  }
  return lines.join('\n');
}

export function exercises(questions: Question[]): string {
  const lines: string[] = [];
  for (let i = 0; i < questions.length; i++) {
    const q = questions[i];
    lines.push('## 第 ' + (i + 1) + ' 题', q.content);
    if (q.options && (q.type === 0 || q.type === 1)) {
      const options = JSON.parse(q.options) as string[];
      for (let k = 0; k < options.length; k++) lines.push('- ' + String.fromCharCode(65 + k) + '. ' + options[k]);
    }
    lines.push('参考答案  ' + q.answer, '解析  ' + (q.explanation || '暂无解析'), '');
  }
  return lines.join('\n');
}

export function schedule(tasks: ReviewTask[]): string {
  const lines: string[] = [];
  let last = '';
  for (const task of tasks) {
    const time = dateFull(task.dueAt);
    const day = time.slice(0, 10);
    if (day !== last) lines.push('## ' + day);
    last = day;
    lines.push('- ' + time.slice(11) + '  ' + (task.kpName || '复习') + ' · 第 ' + (task.stage + 1) +
      ' 轮' + (task.note ? ' · ' + task.note : ''));
  }
  return lines.join('\n');
}
