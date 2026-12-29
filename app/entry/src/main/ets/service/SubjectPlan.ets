import { KnowledgePoint, WeakStat } from '../model/Entities';
import { PlanTaskInput, RemotePlanTask } from '../model/Remote';
import { dateFull } from '../common/Utils';

export interface DailyReview {
  point: KnowledgePoint;
  due: number;
}

// 按学科自动生成复习计划。用户选好学科和复习周期后，系统先决定复习顺序，再把任务分到每天。
export function dailyReviews(points: KnowledgePoint[], stats: WeakStat[], first: number, days: number): DailyReview[] {
  // ① 检查输入。points 是本学科的知识点，stats 是历史练习统计，first 是首次复习的时间戳，days 是复习天数。
  // 如果没有知识点、天数不是 1 到 30 之间的整数，或者时间戳不是有限数值，就返回空列表。
  if (!points.length || !Number.isInteger(days) || days < 1 || days > 30 || !Number.isFinite(first)) return [];

  // ② 确定先复习什么。用 Map 把知识点 ID 和优先级对应起来，排序时就能直接按 ID 查分。
  // 答错过的知识点用薄弱分加 1，即使薄弱分是 0，也能排在没练过的知识点前面。
  // 没练过的知识点在后面查分时默认取 0，练过且从未答错的取 -1，排在最后。
  const priority = new Map<number, number>();
  for (const stat of stats) {
    priority.set(stat.kpId, stat.wrong > 0 ? stat.score + 1 : -1);
  }

  // ③ 按优先级从高到低排序。先用 slice 复制数组，避免改变页面中原有的知识点顺序。
  // 两个知识点优先级相同时，先比较原有顺序 sortOrder，再比较 ID，保证相同输入得到相同顺序。
  const ranked = points.slice().sort((a, b) =>
    (priority.get(b.id) ?? 0) - (priority.get(a.id) ?? 0) || a.sortOrder - b.sortOrder || a.id - b.id);

  // ④ 确定任务总数。取复习天数和知识点数量中的较大值，既能覆盖全部知识点，也能让每天都有任务。
  const count = Math.max(days, ranked.length);
  const result: DailyReview[] = [];
  for (let i = 0; i < count; i++) {
    // ⑤ 计算每项任务安排在哪一天。每次都从首次复习时间算起，避免把前一次的偏移量累加进来。
    // 任务序号 i 从 0 开始，用它乘以复习天数，除以任务总数，再向下取整，就得到相隔的天数。
    // 例如 8 个知识点分 3 天，偏移量依次是 0、0、0、1、1、1、2、2，所以每天分别复习 3、3、2 个。
    const date = new Date(first);
    date.setDate(date.getDate() + Math.floor(i * days / count));

    // ⑥ 用取余运算轮换知识点。排完一轮后，如果还有复习日，就从优先级最高的知识点重新开始。
    // 例如只有“栈”和“队列”两个知识点，安排 5 天时，下标依次是 0、1、0、1、0。
    result.push({ point: ranked[i % ranked.length], due: date.getTime() });
  }

  // 每项结果都包含知识点和复习时间。页面先展示每日安排，用户确认后再保存到复习日历。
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
