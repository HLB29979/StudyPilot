/**
 * 服务端 <-> 端侧 RDB 同步层。
 *
 * 设计：服务端是课程、知识点、题目和画像的权威来源；端侧 RDB 负责缓存与离线展示。
 * 服务端使用字符串 ID（course_/kp_/q_ 前缀），端侧页面使用自增 int，
 * 因此所有同步都通过 AppDatabase 的 remoteId 映射函数完成转换。
 */
import { ApiClient } from './ApiClient';
import { Course, KnowledgeGraph } from '../model/Knowledge';
import { AnswerInput, RemotePlanTask } from '../model/Remote';
import { Question } from '../model/Entities';
import {
  getKpByRemoteId,
  getKps,
  getQuestionCount,
  getQuestionRemoteId,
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
  let count: number = 0;
  for (let i = 0; i < graph.knowledge_points.length; i++) {
    const kp = graph.knowledge_points[i];
    await upsertKpByRemote(localId, kp.id, kp.title, kp.description);
    count += 1;
  }
  return count;
}

/** 去掉模型可能自带的 "A." / "A、" 前缀，避免练习页再自动加一次字母 */
function stripOptionPrefix(text: string): string {
  const value: string = text.trim();
  if (value.length > 2) {
    const first: string = value.charAt(0);
    const second: string = value.charAt(1);
    if ('ABCDEF'.indexOf(first) >= 0 &&
      (second === '.' || second === '、' || second === ')' || second === '．' || second === ' ')) {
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
  const response = await ApiClient.generateCourseExercise(remoteId, count);
  const questions = response.questions;
  // 模型偶尔不返回 knowledge_point_id；此时把题挂到课程知识点上，保证画像可归属
  const courseKps = await getKps(localId);
  let saved: number = 0;
  for (let i = 0; i < questions.length; i++) {
    const q = questions[i];
    let kpLocalId: number = 0;
    if (q.knowledge_point_id !== undefined && q.knowledge_point_id !== null &&
      q.knowledge_point_id.length > 0) {
      const kp = await getKpByRemoteId(q.knowledge_point_id);
      if (kp !== undefined) {
        kpLocalId = kp.id;
      }
    }
    if (kpLocalId === 0 && courseKps.length > 0) {
      kpLocalId = courseKps[i % courseKps.length].id;
    }
    // 模板题库只有单选/多选/判断三型；后端 choice 统一按单选展示
    const localType: number = q.type === 'choice' ? 0 : 0;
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
    await upsertQuestionByRemote(
      localId,
      q.id,
      localType,
      q.question,
      optionsText,
      q.answer,
      explanation,
      kpLocalId
    );
    saved += 1;
  }
  return saved;
}

/** 本地题量不足时自动向服务端补题（网络失败则保持本地题库可用） */
export async function ensureQuestions(subjectLocalId: number, count: number): Promise<void> {
  try {
    const localId: number = await resolveLocalId(subjectLocalId);
    const remoteId: string = await getSubjectRemoteId(localId);
    if (remoteId.length === 0) {
      return;
    }
    const localCount: number = await getQuestionCount(localId);
    if (localCount >= count) {
      return;
    }
    await generateQuestions(localId, count - localCount);
  } catch (e) {
    console.warn('ensureQuestions skipped: ' + JSON.stringify(e));
  }
}

/** 把本次作答异步回传服务端，用于更新掌握度/薄弱点画像 */
export async function submitPractice(
  subjectLocalId: number,
  questions: Question[],
  answers: string[],
  results: boolean[]
): Promise<void> {
  try {
    const localId: number = await resolveLocalId(subjectLocalId);
    const remoteId: string = await getSubjectRemoteId(localId);
    if (remoteId.length === 0) {
      return;
    }
    const batch: AnswerInput[] = [];
    for (let i = 0; i < questions.length; i++) {
      const q: Question = questions[i];
      let questionRemote: string = q.remoteId;
      if (questionRemote.length === 0) {
        questionRemote = await getQuestionRemoteId(q.id);
      }
      if (questionRemote.length === 0) {
        continue;
      }
      const ans: string = answers[i] === undefined ? '' : answers[i];
      const item: AnswerInput = {
        question_id: questionRemote,
        response: ans
      };
      // 判断/简答题没有选项，按端侧判分结果回传自评，避免服务端误判
      if (q.type === 2 && ans.length > 0) {
        item.self_result = results[i] ? 'correct' : 'incorrect';
      }
      batch.push(item);
    }
    if (batch.length === 0) {
      return;
    }
    await ApiClient.submitAnswers(remoteId, batch);
  } catch (e) {
    console.warn('submitPractice to server failed: ' + JSON.stringify(e));
  }
}

/** 拉取服务端复习计划并写入本地 review_task（供日历页展示） */
export async function syncPlan(subjectLocalId: number): Promise<number> {
  const localId: number = await resolveLocalId(subjectLocalId);
  const remoteId: string = await getSubjectRemoteId(localId);
  if (remoteId.length === 0) {
    return 0;
  }
  const tasks: RemotePlanTask[] = await ApiClient.listPlanTasks(remoteId);
  let count: number = 0;
  for (let i = 0; i < tasks.length; i++) {
    const task: RemotePlanTask = tasks[i];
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
    let dueAt: number = Date.parse(task.task_date + 'T09:00:00');
    if (isNaN(dueAt)) {
      dueAt = Date.now();
    }
    await upsertReviewTaskByRemote(task.id, kpLocalId, dueAt, 0, task.title);
    count += 1;
  }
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
