import { getBaseUrl } from '../common/Config';
import { getStore, getQuestions, insertPractice, insertPracticeItem } from '../database/AppDatabase';
import { Practice, PracticeItem, Question } from '../model/Entities';
import { AnswerInput, PastAnswer } from '../model/Remote';
import { ApiClient } from './ApiClient';

class Upload {
  id: number = 0;
  course: string = '';
  total: number = 0;
  answers: AnswerInput[] = [];
}

interface Receipt {
  question_id: string;
  result: string;
}

// 练习记录同时是待发送队列。只重试原地址，绝不把旧作答发送给新配置的服务。
async function uploadPending(): Promise<number> {
  const db = getStore();
  const endpoint = getBaseUrl();
  const rows = await db.querySql(
    `SELECT p.id,s.remoteId,p.attempt,p.createdTime,p.mode,p.totalCount,
            q.remoteId,i.userAnswer,i.spentSeconds
       FROM practice p JOIN subject s ON s.id=p.subjectId
       JOIN practice_item i ON i.practiceId=p.id JOIN question q ON q.id=i.questionId
       WHERE p.pending=1 AND p.endpoint=? AND s.remoteId!='' ORDER BY p.id,i.id`, [endpoint]);
  const groups = new Map<number, Upload>();
  try {
    while (rows.goToNextRow()) {
      const id = rows.getLong(0);
      const entry = groups.get(id) ?? new Upload();
      entry.id = id;
      entry.course = rows.getString(1);
      const attempt = rows.getString(2);
      entry.total = rows.getLong(5);
      const index = entry.answers.length;
      entry.answers.push({
        attempt_id: attempt, position: index, client_event_id: attempt + '_' + index,
        answered_at: new Date(rows.getLong(3)).toISOString(), mode: rows.getLong(4),
        question_id: rows.getString(6), response: rows.getString(7), spent_seconds: rows.getLong(8)
      });
      groups.set(id, entry);
    }
  } finally {
    rows.close();
  }
  let pending = groups.size;
  for (const entry of groups.values()) {
    if (getBaseUrl() !== endpoint) break;
    if (entry.answers.length !== entry.total) continue;
    const answers = entry.answers.filter((a: AnswerInput) => a.question_id.length > 0);
    if (!answers.length) continue;
    try {
      const result = JSON.parse(await ApiClient.submitAnswers(entry.course, answers)) as Receipt[];
      if (answers.length !== result.length ||
        answers.some((a: AnswerInput, i: number) => a.question_id !== result[i].question_id)) continue;
      await db.executeSql('UPDATE practice SET pending=0 WHERE id=? AND endpoint=?', [entry.id, endpoint]);
      pending--;
    } catch (_) {
      // 网络错误或服务端拒绝时保留整份试卷，重试时复用每题的原编号和交卷时间。
      console.warn('Practice upload deferred');
    }
  }
  AppStorage.setOrCreate('pendingPapers', pending);
  return pending;
}

let last: Promise<number> = Promise.resolve(0);

export function retryAnswers(): Promise<number> {
  last = last.then(uploadPending, uploadPending).catch(() => {
    AppStorage.setOrCreate('pendingPapers', -1);
    return -1;
  });
  return last;
}

export async function restoreHistory(subject: number, course: string): Promise<number> {
  const events = await ApiClient.getHistory(course);
  if (!events.length) return 0;
  const bank = await getQuestions(subject);
  const byId = new Map<string, Question>();
  for (const q of bank) if (q.remoteId) byId.set(q.remoteId, q);
  const groups = new Map<string, PastAnswer[]>();
  for (const event of events) {
    if (!event.attempt_id) continue;
    const group: PastAnswer[] = groups.get(event.attempt_id) ?? [];
    group.push(event);
    groups.set(event.attempt_id, group);
  }
  const db = getStore();
  const rows = await db.querySql("SELECT attempt FROM practice WHERE subjectId=? AND attempt!=''", [subject]);
  const existing = new Set<string>();
  try {
    while (rows.goToNextRow()) existing.add(rows.getString(0));
  } finally {
    rows.close();
  }
  let restored = 0;
  for (const group of groups.values()) {
    const first = group[0];
    if (existing.has(first.attempt_id) || !Number.isFinite(Date.parse(first.answered_at))) continue;
    if (group.some((a: PastAnswer, i: number) => a.position !== i || !byId.has(a.question_id))) continue;
    const practice = new Practice();
    practice.subjectId = subject;
    practice.attempt = first.attempt_id;
    practice.mode = first.mode;
    practice.createdTime = Date.parse(first.answered_at);
    practice.totalCount = group.length;
    practice.correctCount = group.filter((a: PastAnswer) => a.result === 'correct').length;
    db.beginTransaction();
    try {
      const id = await insertPractice(practice);
      for (const a of group) {
        const item = new PracticeItem();
        item.practiceId = id;
        item.questionId = (byId.get(a.question_id) as Question).id;
        item.isCorrect = a.result === 'correct' ? 1 : 0;
        item.userAnswer = a.response;
        item.spentSeconds = a.spent_seconds;
        await insertPracticeItem(item);
      }
      db.commit();
      restored++;
    } catch (e) {
      db.rollBack();
      throw new Error((e as Error).message || '练习记录恢复失败');
    }
  }
  return restored;
}
