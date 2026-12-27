/**
 * 服务端 <-> 端侧 RDB 同步层。
 *
 * 设计：服务端是课程、知识点、题目和画像的权威来源；端侧 RDB 负责缓存与离线展示。
 * 服务端使用字符串 ID（course_/kp_/q_ 前缀），端侧页面使用自增 int，
 * 因此所有同步都通过 AppDatabase 的 remoteId 映射函数完成转换。
 */
import { ApiClient } from './ApiClient';
import { Course, KnowledgeGraph } from '../model/Knowledge';
import { restoreHistory, retryAnswers } from './PracticeHistory';
import { PlanTaskInput, RemotePlanTask, RemoteQuestion } from '../model/Remote';
import { ReviewTask } from '../model/Entities';
import { dateFull } from '../common/Utils';
import { queueRefresh } from './ReviewSignals';
import {
  getKpByRemoteId,
  getKps,
  setReviewTaskRemoteId,
  getReviewTasks,
  getKpRemoteId,
  getSubjectByRemoteId,
  getSubjectRemoteId,
  deleteReviewTaskByRemote,
  setMeta,
  getMeta,
  upsertKpByRemote,
  upsertQuestionByRemote,
  upsertReviewTaskByRemote,
  upsertSubjectByRemote
} from '../database/AppDatabase';

export const KEY_CURRENT_LOCAL: string = 'currentCourseLocalId';
export const KEY_CURRENT_REMOTE: string = 'currentCourseRemoteId';
export const KEY_CURRENT_TITLE: string = 'currentCourseTitle';

/** 当前课程的本地学科 id（0 = 未选择） */
export function currentLocalId(): number {
  const v = AppStorage.get<number>(KEY_CURRENT_LOCAL);
  return v === undefined || v === null ? 0 : v;
}

/** 当前课程的服务端 id（空串 = 未选择/离线预置课程） */
export function currentRemoteId(): string {
  const v = AppStorage.get<string>(KEY_CURRENT_REMOTE);
  return v === undefined || v === null ? '' : v;
}

export function currentTitle(): string {
  const v = AppStorage.get<string>(KEY_CURRENT_TITLE);
  return v === undefined || v === null ? '' : v;
}

export function setCurrentCourse(localId: number, remoteId: string, title: string): void {
  AppStorage.setOrCreate<number>(KEY_CURRENT_LOCAL, localId);
  AppStorage.setOrCreate<string>(KEY_CURRENT_REMOTE, remoteId);
  AppStorage.setOrCreate<string>(KEY_CURRENT_TITLE, title);
  // 同时落到 RDB meta，重装/清缓存后 PersistentStorage 会丢，但数据库还在
  setMeta('currentCourseLocalId', `${localId}`);
  setMeta('currentCourseRemoteId', remoteId);
  setMeta('currentCourseTitle', title);
}

/** 本地 ID 为 0 时用当前课程 remoteId 反查并修复，保证同步链路不中断 */
async function resolveLocalId(subjectLocalId: number): Promise<number> {
  if (subjectLocalId > 0) {
    return subjectLocalId;
  }
  const remote: string = currentRemoteId();
  if (remote.length === 0) {
    return 0;
  }
  const found = await getSubjectByRemoteId(remote);
  if (found !== undefined) {
    setCurrentCourse(found.id, remote, found.name);
    return found.id;
  }
  return 0;
}

/** 拉取服务端课程列表并写入本地 subject 表；首次自动选中第一门课程 */
export async function syncCourses(): Promise<number> {
  const courses: Course[] = await ApiClient.listCourses();
  let count: number = 0;
  for (let i = 0; i < courses.length; i++) {
    const course: Course = courses[i];
    let localId: number = await upsertSubjectByRemote(course.id, course.title);
    if (localId <= 0) {
      // insert 返回值异常时按 remoteId 回查，避免把 0 写进当前课程
      const found = await getSubjectByRemoteId(course.id);
      if (found !== undefined) {
        localId = found.id;
      }
    }
    count += 1;
    if (currentLocalId() === 0 && localId > 0) {
      setCurrentCourse(localId, course.id, course.title);
    }
  }
  return count;
}

/** 确保存在当前课程：没有就拉取列表并选第一门 */
export async function ensureCurrentCourse(): Promise<boolean> {
  if (currentLocalId() > 0 && currentRemoteId().length > 0) {
    return true;
  }
  await syncCourses();
  return currentLocalId() > 0 && currentRemoteId().length > 0;
}

/** 把服务端知识点同步到本地（按 remoteId 幂等更新） */
export async function syncKnowledge(subjectLocalId: number): Promise<number> {
  const localId: number = await resolveLocalId(subjectLocalId);
  const remoteId: string = await getSubjectRemoteId(localId);
  if (remoteId.length === 0) {
    return 0;
  }
  const graph: KnowledgeGraph = await ApiClient.getKnowledge(remoteId);
  await setMeta('graph:' + remoteId, JSON.stringify(graph));
  let count: number = 0;
  for (let i = 0; i < graph.knowledge_points.length; i++) {
    const kp = graph.knowledge_points[i];
    await upsertKpByRemote(localId, kp.id, kp.title, kp.description);
    count += 1;
  }
  return count;
}

export class PracticeStart {
  subject: number = 0;
  kp: number = 0;
  ids: number[] = [];
}

let nextStart: PracticeStart | undefined = undefined;

export function preparePractice(subject: number, kp: number, ids: number[]): void {
  const start = new PracticeStart();
  start.subject = subject;
  start.kp = kp;
  start.ids = ids;
  nextStart = start;
}

export function takePractice(): PracticeStart | undefined {
  const start = nextStart;
  nextStart = undefined;
  return start;
}

/** 去掉模型可能自带的 "A." / "A、" 前缀，避免练习页再自动加一次字母 */
function stripOptionPrefix(text: string): string {
  const value: string = text.trim();
  if (value.length > 2) {
    const first: string = value.charAt(0);
    const second: string = value.charAt(1);
    if ('ABCDEF'.indexOf(first) >= 0 &&
      '.、)．）:： '.includes(second)) {
      return value.substring(2).trim();
    }
  }
  return value;
}

/** 按画像让服务端生成选择题，并写入本地题库，返回新增/更新题数 */
export async function generateQuestions(subjectLocalId: number, count: number): Promise<number> {
  const localId: number = await resolveLocalId(subjectLocalId);
  const remoteId: string = await getSubjectRemoteId(localId);
  if (remoteId.length === 0) {
    return 0;
  }
  await retryAnswers();
  await syncKnowledge(localId);
  const response = await ApiClient.generateCourseExercise(remoteId, count);
  const ids = await cacheQuestions(localId, response.questions);
  if (!ids.length) throw new Error('未生成有效的选择题，请重试。');
  preparePractice(localId, 0, ids);
  return ids.length;
}

async function cacheQuestions(localId: number, questions: RemoteQuestion[]): Promise<number[]> {
  const ids: number[] = [];
  for (let i = 0; i < questions.length; i++) {
    const q = questions[i];
    // Only server-backed choices can be submitted and resumed across devices.
    if (q.type !== 'choice' || !q.knowledge_point_id) continue;
    const kp = await getKpByRemoteId(q.knowledge_point_id);
    if (!kp || kp.subjectId !== localId) continue;
    const kpLocalId = kp.id;
    const localType = 0;
    let optionsText: string = '[]';
    if (q.options !== undefined && q.options !== null) {
      const cleaned: string[] = [];
      for (let k = 0; k < q.options.length; k++) {
        cleaned.push(stripOptionPrefix(q.options[k]));
      }
      optionsText = JSON.stringify(cleaned);
    }
    const explanation: string =
      q.explanation === undefined || q.explanation === null ? '' : q.explanation;
    const id = await upsertQuestionByRemote(
      localId,
      q.id,
      localType,
      q.question,
      optionsText,
      q.answer,
      explanation,
      kpLocalId
    );
    if (id > 0 && !ids.includes(id)) ids.push(id);
  }
  return ids;
}

/** 按过滤后的可用题量补缺，不能把历史无效题算进本次练习。 */
export async function supplementQuestions(subjectLocalId: number, missing: number, kpId: number = 0): Promise<void> {
  if (missing <= 0) return;
  try {
    const localId: number = await resolveLocalId(subjectLocalId);
    const remoteId: string = await getSubjectRemoteId(localId);
    if (remoteId.length === 0) {
      return;
    }
    const remoteKp = kpId ? await getKpRemoteId(kpId) : '';
    if (kpId && !remoteKp) return;
    const response = await ApiClient.generateCourseExercise(remoteId, Math.min(30, missing), 'auto', remoteKp);
    await cacheQuestions(localId, response.questions);
  } catch (e) {
    console.warn('supplementQuestions skipped: ' + JSON.stringify(e));
  }
}

/** 同一份试卷在换端后仍沿用相同的任务 ID。预置题库的记录只留在本机。 */
export async function pushPracticeReviews(subject: number, reviews: ReviewTask[], attempt: string): Promise<void> {
  if (!reviews.length || !attempt) return;
  const course = await getSubjectRemoteId(subject);
  if (!course) return;
  const kps = await getKps(subject);
  const inputs: PlanTaskInput[] = [];
  const ids = new Map<string, number>();
  for (let i = 0; i < reviews.length; i++) {
    const task = reviews[i];
    const kp = kps.find((item) => item.id === task.knowledgePointId);
    if (!kp || !kp.remoteId) continue;
    const id = 'task_' + attempt + '_' + i;
    ids.set(id, task.id);
    inputs.push({
      id: id, kp_id: kp.remoteId, task_date: dateFull(task.dueAt).slice(0, 10),
      title: kp.name, status: 'pending', due_at: task.dueAt, stage: 0
    });
  }
  if (!inputs.length) return;
  const batch = await ApiClient.createPlanTasks(course, inputs, false);
  for (const remote of batch.tasks) {
    if (!remote) continue;
    const local = ids.get(remote.id);
    if (local) await setReviewTaskRemoteId(local, remote.id, course);
  }
}

/** 拉取服务端复习计划并写入本地 review_task（供日历页展示） */
export async function syncPlan(subjectLocalId: number): Promise<number> {
  const localId: number = await resolveLocalId(subjectLocalId);
  const remoteId: string = await getSubjectRemoteId(localId);
  if (remoteId.length === 0) {
    return 0;
  }
  const previous = await getReviewTasks();
  const tasks: RemotePlanTask[] = await ApiClient.listPlanTasks(remoteId);
  const received = new Set<string>();
  let count: number = 0;
  for (let i = 0; i < tasks.length; i++) {
    const task: RemotePlanTask = tasks[i];
    received.add(task.id);
    // 服务端已完成/跳过的任务，从本地日历移除，避免同步后“复活”
    if (task.status === 'done' || task.status === 'skipped') {
      await deleteReviewTaskByRemote(task.id);
      count += 1;
      continue;
    }
    let kpLocalId: number = 0;
    if (task.kp_id !== undefined && task.kp_id !== null && task.kp_id.length > 0) {
      const kp = await getKpByRemoteId(task.kp_id);
      if (kp !== undefined) {
        kpLocalId = kp.id;
      }
    }
    const old = previous.find((item) => item.remoteId === task.id);
    let dueAt = task.due_at ?? Date.parse(task.task_date + 'T09:00:00');
    // Older server builds only provide the day. Retain this device's clock time.
    if (!task.due_at && old) {
      const date = new Date(dueAt);
      const before = new Date(old.dueAt);
      date.setHours(before.getHours(), before.getMinutes(), before.getSeconds(), 0);
      dueAt = date.getTime();
    }
    if (isNaN(dueAt)) continue;
    await upsertReviewTaskByRemote(task.id, kpLocalId, dueAt, task.stage ?? old?.stage ?? 0, task.title, remoteId);
    count += 1;
  }
  // Only remove previously synchronised tasks for this course after a full successful GET.
  for (const item of previous) {
    if (item.courseRemoteId === remoteId && item.remoteId && !received.has(item.remoteId)) {
      await deleteReviewTaskByRemote(item.remoteId);
    }
  }
  queueRefresh();
  return count;
}

export async function syncStudyData(courseId: string = ''): Promise<number> {
  await retryAnswers();
  const courses = await ApiClient.listCourses();
  let count = 0;
  for (const course of courses) {
    if (courseId && course.id !== courseId) continue;
    const local = await upsertSubjectByRemote(course.id, course.title);
    if (local <= 0) throw new Error('课程同步失败');
    await syncKnowledge(local);
    await syncPlan(local);
    await cacheQuestions(local, await ApiClient.listQuestions(course.id));
    if (!courseId) {
      await restoreHistory(local, course.id);
      await setMeta('profile:' + course.id, JSON.stringify(await ApiClient.getProfile(course.id)));
    }
    if (!courseId && currentLocalId() === 0) setCurrentCourse(local, course.id, course.title);
    count++;
  }
  if (courseId && count === 0) throw new Error('请确认两台设备连接同一服务端');
  await markSynced();
  return count;
}

/** 记录上次同步时间，设置页可展示 */
export async function markSynced(): Promise<void> {
  const now: string = new Date().toISOString();
  await setMeta('lastSyncAt', now);
}

export async function lastSyncAt(): Promise<string> {
  return await getMeta('lastSyncAt');
}
