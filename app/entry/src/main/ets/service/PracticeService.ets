/**
 * 练习服务：选题、判分、落库
 */
import { getQuestions, getStore, insertPractice, insertPracticeItem, insertReviewTask } from '../database/AppDatabase';
import { Question, Practice, PracticeItem, ReviewTask } from '../model/Entities';
import { getBaseUrl } from '../common/Config';
import { sortedLetters } from '../common/Utils';
import { queueRefresh } from './ReviewSignals';

/** 练习配置 */
export interface PracticeConfig {
  subjectId: number;
  kpId: number; // 0 = 全部
  count: number;
  mode: number; // 0 练习 1 模拟考
}

/** 旧题保留在历史记录里。普通队列的完整排列题可在离线时核对唯一解。 */
function usableForPractice(q: Question): boolean {
  if (q.type !== 0 || !q.remoteId) return true;
  const stem = q.content.normalize('NFKC').replace(/\s+/g, '');
  if (!/出队(序列|顺序|次序)/.test(stem) || /双端|优先|栈|多个队列|两个队列|队首插入|队尾删除/.test(stem)) {
    return true;
  }
  const match = /([A-Za-z0-9](?:[、,][A-Za-z0-9])+)(?:依次|顺序)入队/.exec(stem);
  if (!match) return true;
  const order = match[1].replace(/[、,]/g, '');
  const sorted = sortedLetters(order);
  const negative = /不可能|不能|不正确|错误|不合法|无法|不符合/.test(stem);
  let valid: string = '';
  try {
    const options = JSON.parse(q.options) as string[];
    for (let i = 0; i < options.length; i++) {
      const sequence = options[i].normalize('NFKC').replace(/[\s、,→]/g, '');
      if (sortedLetters(sequence) !== sorted) return true;
      if ((sequence === order) !== negative) valid += String.fromCharCode(65 + i);
    }
  } catch (_) {
    return false;
  }
  return valid.length === 1 && valid === q.answer;
}

export async function practiceBank(subjectId: number): Promise<Question[]> {
  const questions = await getQuestions(subjectId);
  return questions.filter(usableForPractice);
}

/** 根据配置选取题目（智能出题：可传重点知识点列表加权，此处简化先随机） */
export async function pickQuestions(cfg: PracticeConfig): Promise<Question[]> {
  let all = await practiceBank(cfg.subjectId);
  if (cfg.kpId > 0) {
    // 只保留属于该知识点的题目
    const filtered: Question[] = [];
    const qk = await getStore().querySql(
      `SELECT questionId FROM question_kp WHERE knowledgePointId = ${cfg.kpId}`);
    const ownIds: number[] = [];
    try {
      while (qk.goToNextRow()) {
        ownIds.push(qk.getLong(qk.getColumnIndex('questionId')));
      }
    } finally {
      qk.close();
    }
    for (let i = 0; i < all.length; i++) {
      if (ownIds.indexOf(all[i].id) >= 0) filtered.push(all[i]);
    }
    all = filtered;
  }
  // Fisher-Yates 洗牌
  for (let i = all.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const t = all[i];
    all[i] = all[j];
    all[j] = t;
  }
  return all.slice(0, Math.min(cfg.count, all.length));
}

/** 判定单题对错。userAnswer: 单选字母 / 多选字母串 / 判断对错 / 简答文本 */
export function judge(question: Question, userAnswer: string): boolean {
  const type = question.type;
  if (type === 0 || type === 1) {
    return sortedLetters(question.answer) === sortedLetters(userAnswer);
  }
  if (type === 2) {
    return question.answer === userAnswer;
  }
  // 简答：当前简化——用户自评，内部统一返回 answer 非空视为需自评
  return question.answer === userAnswer || userAnswer.length === 0;
}

/** 提交练习：写入 practice + practice_item */
export async function submitPractice(cfg: PracticeConfig, questionIds: number[],
  answers: string[], results: boolean[], seconds: number[], reviews: ReviewTask[] = [], attempt: string = ''): Promise<number> {
  const p = new Practice();
  p.subjectId = cfg.subjectId;
  p.attempt = attempt;
  p.pending = attempt.length ? 1 : 0;
  p.endpoint = attempt.length ? getBaseUrl() : '';
  p.createdTime = Date.now();
  p.totalCount = questionIds.length;
  let correct = 0;
  for (let i = 0; i < results.length; i++) {
    if (results[i]) correct += 1;
  }
  p.correctCount = correct;
  p.mode = cfg.mode;
  const pid = await insertPractice(p);
  for (let i = 0; i < questionIds.length; i++) {
    const it = new PracticeItem();
    it.practiceId = pid;
    it.questionId = questionIds[i];
    it.isCorrect = results[i] ? 1 : 0;
    it.userAnswer = answers[i] ?? '';
    it.spentSeconds = seconds[i];
    await insertPracticeItem(it);

    // 答错的知识点自动进入复习计划
    if (!results[i]) {
      const kps = await kpIdsOf(questionIds[i]);
      const now = Date.now();
      for (let k = 0; k < kps.length; k++) {
        const due = now + 1 * 86400000; // 首轮复习：明天
        try {
          const task = new ReviewTask();
          task.knowledgePointId = kps[k];
          task.dueAt = due;
          task.id = await insertReviewTask(kps[k], due, 0);
          reviews.push(task);
        } catch (e) {
          console.error('insert review failed: ' + JSON.stringify(e));
        }
      }
    }
  }
  if (reviews.length) queueRefresh();
  return pid;
}

async function kpIdsOf(questionId: number): Promise<number[]> {
  const r = await getStore().querySql(
    `SELECT knowledgePointId FROM question_kp WHERE questionId = ${questionId}`);
  const ids: number[] = [];
  try {
    while (r.goToNextRow()) {
      ids.push(r.getLong(r.getColumnIndex('knowledgePointId')));
    }
  } finally {
    r.close();
  }
  return ids;
}
