import { MasteryPoint, PlanTaskInput, RemotePlanTask } from '../model/Remote';
import { dateFull, masteryLabel } from '../common/Utils';

export function validDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const stamp = Date.parse(value + 'T12:00:00');
  return Number.isFinite(stamp) && dateFull(stamp).slice(0, 10) === value;
}

function rank(point: MasteryPoint): number {
  if (point.level === 'unmastered') return 0;
  if (point.level === 'fuzzy') return 1;
  if (point.level === 'insufficient') return 2;
  return 3;
}

export class Proposal {
  tasks: PlanTaskInput[] = [];
  kept: number = 0;
}

// 每个知识点对应一个稳定任务，后续复习轮次由日历的完成操作推进。
export function propose(course: string, exam: string, points: MasteryPoint[],
  previous: RemotePlanTask[], now: number): Proposal {
  if (!validDate(exam)) throw new Error('请填写真实的考试日期，格式为 YYYY-MM-DD');
  const first = new Date(now);
  first.setHours(19, 0, 0, 0);
  if (first.getTime() <= now + 60000) {
    first.setTime(now + 5 * 60000);
    first.setSeconds(0, 0);
  }
  const day = dateFull(first.getTime()).slice(0, 10);
  const days = (Date.parse(exam + 'T00:00:00Z') - Date.parse(day + 'T00:00:00Z')) / 86400000;
  if (days < 1) throw new Error('请选择今天之后的考试日期，考试前需留出复习时间。');
  if (!points.length) throw new Error('请先为当前课程导入知识点。');
  const result = new Proposal();
  const protectedIds = new Set<string>();
  for (const task of previous) {
    if (task.manual || task.status !== 'pending') protectedIds.add(task.id);
  }
  const sorted = points.slice().sort((a: MasteryPoint, b: MasteryPoint) =>
    rank(a) - rank(b) || b.error_count - a.error_count || a.kp_id.localeCompare(b.kp_id));
  const available = sorted.filter((p: MasteryPoint) => !protectedIds.has('exam_' + course + '_' + p.kp_id));
  result.kept = sorted.length - available.length;
  for (let i = 0; i < available.length; i++) {
    const point = available[i];
    const target = new Date(first.getTime());
    const delta = Math.floor(i * days / available.length);
    target.setDate(target.getDate() + delta);
    if (delta > 0) target.setHours(19, 0, 0, 0);
    const action = point.error_count > 0 ? '复盘错题' : rank(point) < 2 ? '巩固基础' : '回顾要点';
    result.tasks.push({
      id: 'exam_' + course + '_' + point.kp_id, kp_id: point.kp_id,
      task_date: dateFull(target.getTime()).slice(0, 10), due_at: target.getTime(),
      title: point.title + ' · ' + masteryLabel(point.level, point.label) + ' · ' + action, status: 'pending', stage: 0
    });
  }
  return result;
}
