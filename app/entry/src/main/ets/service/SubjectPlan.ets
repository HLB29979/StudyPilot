import { KnowledgePoint, WeakStat } from '../model/Entities';
import { PlanTaskInput, RemotePlanTask } from '../model/Remote';
import { dateFull } from '../common/Utils';

export interface DailyReview {
  point: KnowledgePoint;
  due: number;
}

// 先排有错题的薄弱点，再排未练习和已答对的知识点。同日不重复。
export function dailyReviews(points: KnowledgePoint[], stats: WeakStat[], first: number, days: number): DailyReview[] {
  if (!points.length || !Number.isInteger(days) || days < 1 || days > 30 || !Number.isFinite(first)) return [];
  const priority = new Map<number, number>();
  for (const stat of stats) {
    priority.set(stat.kpId, stat.wrong > 0 ? stat.score + 1 : -1);
  }
  const ranked = points.slice().sort((a, b) =>
    (priority.get(b.id) ?? 0) - (priority.get(a.id) ?? 0) || a.sortOrder - b.sortOrder || a.id - b.id);
  const count = Math.max(days, ranked.length);
  const result: DailyReview[] = [];
  for (let i = 0; i < count; i++) {
    const date = new Date(first);
    date.setDate(date.getDate() + Math.floor(i * days / count));
    result.push({ point: ranked[i % ranked.length], due: date.getTime() });
  }
  return result;
}

export function newDailyTasks(course: string, reviews: DailyReview[], previous: RemotePlanTask[],
  note: string): PlanTaskInput[] {
  const known = new Set<string>();
  for (const task of previous) {
    known.add(task.id);
    if (task.kp_id) known.add('daily_' + course + '_' + task.kp_id + '_' + task.task_date);
  }
  const tasks: PlanTaskInput[] = [];
  for (const review of reviews) {
    const day = dateFull(review.due).slice(0, 10);
    const kp = review.point.remoteId;
    if (!kp) throw new Error('请先同步课程知识点');
    const id = 'daily_' + course + '_' + kp + '_' + day;
    if (known.has(id)) continue;
    known.add(id);
    tasks.push({ id: id, kp_id: kp, task_date: day, due_at: review.due, stage: 0,
      title: review.point.name + (note ? ' · ' + note : ''), status: 'pending' });
  }
  return tasks;
}
