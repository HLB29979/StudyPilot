/**
 * RDB 数据库封装：建表 + 基础 DAO
 * 使用 relationalStore 本地关系型数据库
 */
import { relationalStore } from '@kit.ArkData';
import { choiceAnswer, reviewTitle } from '../common/Utils';
import { common } from '@kit.AbilityKit';
import { Subject, KnowledgePoint, Question, Practice, PracticeItem, ReviewTask, PracticeRecord } from '../model/Entities';

const DB_NAME = 'mistake_book.db';
export const STORE_CONFIG: relationalStore.StoreConfig = {
  name: DB_NAME,
  securityLevel: relationalStore.SecurityLevel.S1,
};

let store: relationalStore.RdbStore | undefined = undefined;

/** 初始化数据库，创建表 */
export async function initDb(context: common.Context): Promise<boolean> {
  try {
    if (store) return true;
    store = await relationalStore.getRdbStore(context, STORE_CONFIG);
    await createTables();
    return true;
  } catch (e) {
    console.error('initDb failed: ' + JSON.stringify(e));
    return false;
  }
}

export function getStore(): relationalStore.RdbStore {
  if (!store) {
    throw new Error('DB not initialized');
  }
  return store;
}

async function createTables(): Promise<void> {
  const s = getStore();
  const sqls: string[] = [
    `CREATE TABLE IF NOT EXISTS subject (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       name TEXT NOT NULL,
       remoteId TEXT DEFAULT ''
     )`,
    `CREATE TABLE IF NOT EXISTS knowledge_point (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       subjectId INTEGER NOT NULL,
       name TEXT NOT NULL,
       parentId INTEGER DEFAULT 0,
       sortOrder INTEGER DEFAULT 0,
       description TEXT DEFAULT '',
       remoteId TEXT DEFAULT ''
     )`,
    `CREATE TABLE IF NOT EXISTS question (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       subjectId INTEGER NOT NULL,
       type INTEGER NOT NULL DEFAULT 0,
       content TEXT NOT NULL,
       options TEXT DEFAULT '',
       answer TEXT DEFAULT '',
       explanation TEXT DEFAULT '',
       remoteId TEXT DEFAULT ''
     )`,
    `CREATE TABLE IF NOT EXISTS question_kp (
       questionId INTEGER NOT NULL,
       knowledgePointId INTEGER NOT NULL
     )`,
    `CREATE TABLE IF NOT EXISTS practice (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       subjectId INTEGER NOT NULL,
       createdTime INTEGER NOT NULL,
       totalCount INTEGER NOT NULL,
       correctCount INTEGER NOT NULL,
       mode INTEGER NOT NULL DEFAULT 0
     )`,
    `CREATE TABLE IF NOT EXISTS practice_item (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       practiceId INTEGER NOT NULL,
       questionId INTEGER NOT NULL,
       isCorrect INTEGER NOT NULL DEFAULT 0,
       userAnswer TEXT DEFAULT '',
       spentSeconds INTEGER DEFAULT 0
     )`,
    `CREATE TABLE IF NOT EXISTS review_task (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       knowledgePointId INTEGER NOT NULL,
       dueAt INTEGER NOT NULL,
       stage INTEGER NOT NULL DEFAULT 0,
       createdAt INTEGER NOT NULL,
       note TEXT DEFAULT '',
       courseRemoteId TEXT DEFAULT '',
       remoteId TEXT DEFAULT ''
     )`,
    `CREATE TABLE IF NOT EXISTS meta (
       key TEXT PRIMARY KEY,
       value TEXT NOT NULL DEFAULT ''
     )`,
    `CREATE TABLE IF NOT EXISTS mastered_question (
       questionId INTEGER PRIMARY KEY
     )`,
  ];
  for (let i = 0; i < sqls.length; i++) {
    await s.executeSql(sqls[i]);
  }
  // 兼容旧库：knowledge_point 新增 description（知识点要点）字段
  try {
    await s.executeSql(`ALTER TABLE knowledge_point ADD COLUMN description TEXT DEFAULT ''`);
  } catch (e) {
    // 字段已存在时忽略
  }
  // 兼容旧库：review_task 新增 note（自定义计划备注）字段
  try {
    await s.executeSql(`ALTER TABLE review_task ADD COLUMN note TEXT DEFAULT ''`);
  } catch (e) {
    // 字段已存在时忽略
  }
  // 与服务端 ID 对应的远端标识（服务端使用 kp_/q_/course_ 前缀字符串 ID）
  const migrations: string[] = [
    `ALTER TABLE practice ADD COLUMN attempt TEXT DEFAULT ''`,
    `ALTER TABLE practice ADD COLUMN endpoint TEXT DEFAULT ''`,
    `ALTER TABLE practice ADD COLUMN pending INTEGER DEFAULT 0`,
    `ALTER TABLE subject ADD COLUMN remoteId TEXT DEFAULT ''`,
    `ALTER TABLE knowledge_point ADD COLUMN remoteId TEXT DEFAULT ''`,
    `ALTER TABLE question ADD COLUMN remoteId TEXT DEFAULT ''`,
    `ALTER TABLE review_task ADD COLUMN remoteId TEXT DEFAULT ''`,
    `ALTER TABLE review_task ADD COLUMN courseRemoteId TEXT DEFAULT ''`
  ];
  for (let i = 0; i < migrations.length; i++) {
    try {
      await s.executeSql(migrations[i]);
    } catch (e) {
      // 字段已存在时忽略
    }
  }
  await s.executeSql("CREATE UNIQUE INDEX IF NOT EXISTS idx_attempt ON practice(subjectId,attempt) WHERE attempt != ''");
}

// ---------------- Subject DAO ----------------
export async function insertSubject(name: string): Promise<number> {
  const v: relationalStore.ValuesBucket = { 'name': name };
  return await getStore().insert('subject', v);
}

export async function getSubjects(): Promise<Subject[]> {
  const r = await getStore().querySql('SELECT * FROM subject ORDER BY id ASC');
  const list: Subject[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new Subject();
      it.id = r.getLong(r.getColumnIndex('id'));
      it.name = r.getString(r.getColumnIndex('name'));
      it.remoteId = r.getString(r.getColumnIndex('remoteId'));
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

export async function deleteSubject(id: number): Promise<void> {
  // 级联：删除知识点 -> 题 -> 关联 -> 复习计划
  const kps = await getKps(id);
  for (let i = 0; i < kps.length; i++) {
    await deleteKp(kps[i].id);
  }
  const p = new relationalStore.RdbPredicates('subject');
  p.equalTo('id', id);
  await getStore().delete(p);
}

// ---------------- Meta（键值配置：种子版本等） ----------------
export async function getMeta(key: string): Promise<string> {
  const r = await getStore().querySql(
    'SELECT value FROM meta WHERE key = ?', [key]);
  try {
    if (r.goToNextRow()) {
      return r.getString(r.getColumnIndex('value'));
    }
  } finally {
    r.close();
  }
  return '';
}

export async function setMeta(key: string, value: string): Promise<void> {
  const v: relationalStore.ValuesBucket = { 'key': key, 'value': value };
  // key 为主键：重复写入需 REPLACE，否则触发 UNIQUE 约束失败导致重置流程中断
  await getStore().insert('meta', v, relationalStore.ConflictResolution.ON_CONFLICT_REPLACE);
}

// ---------------- 已掌握错题 ----------------
export async function insertMasteredQuestion(questionId: number): Promise<void> {
  const v: relationalStore.ValuesBucket = { 'questionId': questionId };
  // questionId 为主键：同一题多次标记已掌握需 REPLACE，避免 UNIQUE 约束失败
  await getStore().insert('mastered_question', v, relationalStore.ConflictResolution.ON_CONFLICT_REPLACE);
}

export async function getMasteredQuestions(): Promise<number[]> {
  const r = await getStore().querySql('SELECT questionId FROM mastered_question');
  const ids: number[] = [];
  try {
    while (r.goToNextRow()) {
      ids.push(r.getLong(r.getColumnIndex('questionId')));
    }
  } finally {
    r.close();
  }
  return ids;
}

// ---------------- KnowledgePoint DAO ----------------
export async function insertKp(subjectId: number, name: string, parentId: number,
  description: string = ''): Promise<number> {
  const v: relationalStore.ValuesBucket = {
    'subjectId': subjectId,
    'name': name,
    'parentId': parentId,
    'sortOrder': 0,
    'description': description
  };
  return await getStore().insert('knowledge_point', v);
}

/** 更新知识点要点（预置内容升级时补齐） */
export async function setKpDescription(id: number, description: string): Promise<void> {
  const v: relationalStore.ValuesBucket = { 'description': description };
  const p = new relationalStore.RdbPredicates('knowledge_point');
  p.equalTo('id', id);
  await getStore().update(v, p);
}

export async function getKps(subjectId: number): Promise<KnowledgePoint[]> {
  let r: relationalStore.ResultSet;
  if (subjectId > 0) {
    const p = new relationalStore.RdbPredicates('knowledge_point');
    p.equalTo('subjectId', subjectId);
    p.orderByAsc('sortOrder');
    p.orderByAsc('id');
    r = await getStore().query(p, ['id', 'subjectId', 'name', 'parentId', 'sortOrder', 'description', 'remoteId']);
  } else {
    r = await getStore().querySql('SELECT id, subjectId, name, parentId, sortOrder, description, remoteId FROM knowledge_point ORDER BY sortOrder ASC, id ASC');
  }
  const list: KnowledgePoint[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new KnowledgePoint();
      it.id = r.getLong(r.getColumnIndex('id'));
      it.subjectId = r.getLong(r.getColumnIndex('subjectId'));
      it.name = r.getString(r.getColumnIndex('name'));
      it.parentId = r.getLong(r.getColumnIndex('parentId'));
      it.sortOrder = r.getLong(r.getColumnIndex('sortOrder'));
      it.description = r.getString(r.getColumnIndex('description'));
      it.remoteId = r.getString(r.getColumnIndex('remoteId'));
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

export async function deleteKp(id: number): Promise<void> {
  const p = new relationalStore.RdbPredicates('knowledge_point');
  p.equalTo('id', id);
  await getStore().delete(p);
  const p2 = new relationalStore.RdbPredicates('question_kp');
  p2.equalTo('knowledgePointId', id);
  await getStore().delete(p2);
  const p3 = new relationalStore.RdbPredicates('review_task');
  p3.equalTo('knowledgePointId', id);
  await getStore().delete(p3);
}

export async function deleteMasteredQuestion(questionId: number): Promise<void> {
  const p = new relationalStore.RdbPredicates('mastered_question');
  p.equalTo('questionId', questionId);
  await getStore().delete(p);
}

// ---------------- Question DAO ----------------
export async function insertQuestion(q: Question): Promise<number> {
  const v: relationalStore.ValuesBucket = {
    'subjectId': q.subjectId,
    'type': q.type,
    'content': q.content,
    'options': q.options,
    'answer': q.answer,
    'explanation': q.explanation
  };
  return await getStore().insert('question', v);
}

export async function insertQuestionKp(qid: number, kpid: number): Promise<void> {
  const v: relationalStore.ValuesBucket = { 'questionId': qid, 'knowledgePointId': kpid };
  await getStore().insert('question_kp', v);
}

export async function getQuestions(subjectId: number): Promise<Question[]> {
  const r = await getStore().querySql(
    `SELECT q.id, q.subjectId, q.type, q.content, q.options, q.answer, q.explanation, q.remoteId,
            GROUP_CONCAT(kp.name) AS kpNames
     FROM question q
     LEFT JOIN question_kp qk ON q.id = qk.questionId
     LEFT JOIN knowledge_point kp ON qk.knowledgePointId = kp.id
     WHERE q.subjectId = ${subjectId}
     GROUP BY q.id
     ORDER BY q.id ASC`);
  const list: Question[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new Question();
      it.id = r.getLong(r.getColumnIndex('id'));
      it.subjectId = r.getLong(r.getColumnIndex('subjectId'));
      it.type = r.getLong(r.getColumnIndex('type'));
      it.content = r.getString(r.getColumnIndex('content'));
      it.options = r.getString(r.getColumnIndex('options'));
      it.answer = r.getString(r.getColumnIndex('answer'));
      it.explanation = r.getString(r.getColumnIndex('explanation'));
      it.remoteId = r.getString(r.getColumnIndex('remoteId'));
      if (it.type === 0 && it.remoteId) it.answer = choiceAnswer(it.answer, it.options);
      const names = r.getString(r.getColumnIndex('kpNames'));
      it.kpNames = names;
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

export async function deleteQuestion(id: number): Promise<void> {
  const p = new relationalStore.RdbPredicates('question');
  p.equalTo('id', id);
  await getStore().delete(p);
  const p2 = new relationalStore.RdbPredicates('question_kp');
  p2.equalTo('questionId', id);
  await getStore().delete(p2);
}

// ---------------- Practice DAO ----------------
export async function insertPractice(p: Practice): Promise<number> {
  const v: relationalStore.ValuesBucket = {
    'subjectId': p.subjectId,
    'createdTime': p.createdTime,
    'totalCount': p.totalCount,
    'correctCount': p.correctCount,
    'mode': p.mode, 'attempt': p.attempt, 'endpoint': p.endpoint, 'pending': p.pending
  };
  return await getStore().insert('practice', v);
}

export async function insertPracticeItem(it: PracticeItem): Promise<number> {
  const v: relationalStore.ValuesBucket = {
    'practiceId': it.practiceId,
    'questionId': it.questionId,
    'isCorrect': it.isCorrect,
    'userAnswer': it.userAnswer,
    'spentSeconds': it.spentSeconds
  };
  return await getStore().insert('practice_item', v);
}

export async function getPracticeItems(kpId: number = 0): Promise<PracticeItem[]> {
  const r = await getStore().querySql(
    `SELECT pi.id, pi.practiceId, pi.questionId, pi.isCorrect, pi.userAnswer, pi.spentSeconds,
            p.createdTime AS createdTime, q.subjectId AS subjectId, q.content AS qContent,
            q.answer AS qAnswer, q.explanation AS qExplanation, kp.name AS kpNames
     FROM practice_item pi
     LEFT JOIN practice p ON pi.practiceId = p.id
     LEFT JOIN question q ON pi.questionId = q.id
     LEFT JOIN question_kp qk ON pi.questionId = qk.questionId
     LEFT JOIN knowledge_point kp ON qk.knowledgePointId = kp.id
     WHERE ${kpId > 0 ? 'kp.id = ' + kpId : '1=1'}
     ORDER BY pi.id ASC`);
  const list: PracticeItem[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new PracticeItem();
      it.id = r.getLong(r.getColumnIndex('id'));
      it.practiceId = r.getLong(r.getColumnIndex('practiceId'));
      it.questionId = r.getLong(r.getColumnIndex('questionId'));
      it.isCorrect = r.getLong(r.getColumnIndex('isCorrect'));
      it.userAnswer = r.getString(r.getColumnIndex('userAnswer'));
      it.spentSeconds = r.getLong(r.getColumnIndex('spentSeconds'));
      it.createdTime = r.getLong(r.getColumnIndex('createdTime'));
      it.subjectId = r.getLong(r.getColumnIndex('subjectId'));
      it.questionContent = r.getString(r.getColumnIndex('qContent'));
      it.answer = r.getString(r.getColumnIndex('qAnswer'));
      it.explanation = r.getString(r.getColumnIndex('qExplanation'));
      it.kpNames = r.getString(r.getColumnIndex('kpNames'));
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

// ---------------- ReviewTask DAO ----------------
export async function insertReviewTask(kpId: number, dueAt: number, stage: number,
  note: string = ''): Promise<number> {
  const v: relationalStore.ValuesBucket = {
    'knowledgePointId': kpId,
    'dueAt': dueAt,
    'stage': stage,
    'createdAt': Date.now(),
    'note': note
  };
  return await getStore().insert('review_task', v);
}

/** 调整计划时间（自由改期） */
export async function updateReviewTaskDue(id: number, dueAt: number): Promise<void> {
  const v: relationalStore.ValuesBucket = { 'dueAt': dueAt };
  const p = new relationalStore.RdbPredicates('review_task');
  p.equalTo('id', id);
  await getStore().update(v, p);
}

export async function getReviewTasks(): Promise<ReviewTask[]> {
  const r = await getStore().querySql(
    `SELECT t.id, t.knowledgePointId, t.dueAt, t.stage, t.createdAt, t.note, t.remoteId, kp.name AS kpName,
            COALESCE(NULLIF(t.courseRemoteId, ''), s.remoteId, '') AS owner
     FROM review_task t
     LEFT JOIN knowledge_point kp ON t.knowledgePointId = kp.id
     LEFT JOIN subject s ON kp.subjectId = s.id
     ORDER BY t.dueAt ASC`);
  const list: ReviewTask[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new ReviewTask();
      it.courseRemoteId = r.getString(r.getColumnIndex('owner'));
      it.id = r.getLong(r.getColumnIndex('id'));
      it.knowledgePointId = r.getLong(r.getColumnIndex('knowledgePointId'));
      it.dueAt = r.getLong(r.getColumnIndex('dueAt'));
      it.stage = r.getLong(r.getColumnIndex('stage'));
      it.createdAt = r.getLong(r.getColumnIndex('createdAt'));
      it.remoteId = r.getString(r.getColumnIndex('remoteId'));
      it.note = reviewTitle(it.remoteId, r.getString(r.getColumnIndex('note')));
      it.kpName = r.getString(r.getColumnIndex('kpName'));
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

export async function deleteReviewTask(id: number): Promise<void> {
  const p = new relationalStore.RdbPredicates('review_task');
  p.equalTo('id', id);
  await getStore().delete(p);
}

// ---------------- Practice 记录 ----------------
export async function getPractices(): Promise<PracticeRecord[]> {
  const r = await getStore().querySql(
    `SELECT p.id, p.subjectId, p.createdTime, p.totalCount, p.correctCount, p.mode, s.name AS subjectName
     FROM practice p
     LEFT JOIN subject s ON p.subjectId = s.id
     ORDER BY p.createdTime DESC`);
  const list: PracticeRecord[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new PracticeRecord();
      it.id = r.getLong(r.getColumnIndex('id'));
      it.subjectId = r.getLong(r.getColumnIndex('subjectId'));
      it.createdTime = r.getLong(r.getColumnIndex('createdTime'));
      it.totalCount = r.getLong(r.getColumnIndex('totalCount'));
      it.correctCount = r.getLong(r.getColumnIndex('correctCount'));
      it.mode = r.getLong(r.getColumnIndex('mode'));
      it.subjectName = r.getString(r.getColumnIndex('subjectName'));
      it.rate = it.totalCount > 0 ? Math.round(it.correctCount / it.totalCount * 100) : 0;
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

/** 单次练习/考试的答题明细（含题干、选项、答案、解析、知识点） */
export async function getPracticeItemsByPractice(practiceId: number): Promise<PracticeItem[]> {
  const r = await getStore().querySql(
    `SELECT pi.id, pi.practiceId, pi.questionId, pi.isCorrect, pi.userAnswer, pi.spentSeconds,
            q.type AS qType, q.content AS qContent, q.options AS qOptions,
            q.answer AS qAnswer, q.explanation AS qExplanation,
            GROUP_CONCAT(kp.name) AS kpNames
     FROM practice_item pi
     LEFT JOIN question q ON pi.questionId = q.id
     LEFT JOIN question_kp qk ON pi.questionId = qk.questionId
     LEFT JOIN knowledge_point kp ON qk.knowledgePointId = kp.id
     WHERE pi.practiceId = ${practiceId}
     GROUP BY pi.id
     ORDER BY pi.id ASC`);
  const list: PracticeItem[] = [];
  try {
    while (r.goToNextRow()) {
      const it = new PracticeItem();
      it.id = r.getLong(r.getColumnIndex('id'));
      it.practiceId = r.getLong(r.getColumnIndex('practiceId'));
      it.questionId = r.getLong(r.getColumnIndex('questionId'));
      it.isCorrect = r.getLong(r.getColumnIndex('isCorrect'));
      it.userAnswer = r.getString(r.getColumnIndex('userAnswer'));
      it.spentSeconds = r.getLong(r.getColumnIndex('spentSeconds'));
      it.type = r.getLong(r.getColumnIndex('qType'));
      it.questionContent = r.getString(r.getColumnIndex('qContent'));
      it.options = r.getString(r.getColumnIndex('qOptions'));
      it.answer = r.getString(r.getColumnIndex('qAnswer'));
      it.explanation = r.getString(r.getColumnIndex('qExplanation'));
      it.kpNames = r.getString(r.getColumnIndex('kpNames'));
      list.push(it);
    }
  } finally {
    r.close();
  }
  return list;
}

// ---------------- 服务端对象映射（remoteId） ----------------

/** 转义 SQL 字符串字面量中的单引号 */
function sqlStr(value: string): string {
  return `'${value.replace(/'/g, "''")}'`;
}

/** 按服务端课程 ID 查找或创建本地学科，返回本地 id */
export async function upsertSubjectByRemote(remoteId: string, name: string): Promise<number> {
  const r = await getStore().querySql(`SELECT id FROM subject WHERE remoteId = ${sqlStr(remoteId)}`);
  let localId = 0;
  try {
    if (r.goToNextRow()) {
      localId = r.getLong(r.getColumnIndex('id'));
    }
  } finally {
    r.close();
  }
  if (localId > 0) {
    const v: relationalStore.ValuesBucket = { 'name': name };
    const p = new relationalStore.RdbPredicates('subject');
    p.equalTo('id', localId);
    await getStore().update(v, p);
    return localId;
  }
  const bucket: relationalStore.ValuesBucket = { 'name': name, 'remoteId': remoteId };
  return await getStore().insert('subject', bucket);
}

/** 读取本地学科对应的服务端课程 ID（空串表示本地预置课程） */
export async function getSubjectRemoteId(localId: number): Promise<string> {
  const r = await getStore().querySql(`SELECT remoteId FROM subject WHERE id = ${localId}`);
  let value = '';
  try {
    if (r.goToNextRow()) {
      value = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return value;
}

/** 按服务端课程 ID 查找本地学科 */
export async function getSubjectByRemoteId(remoteId: string): Promise<Subject | undefined> {
  const r = await getStore().querySql(`SELECT id, name, remoteId FROM subject WHERE remoteId = ${sqlStr(remoteId)}`);
  let subject: Subject | undefined = undefined;
  try {
    if (r.goToNextRow()) {
      subject = new Subject();
      subject.id = r.getLong(r.getColumnIndex('id'));
      subject.name = r.getString(r.getColumnIndex('name'));
      subject.remoteId = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return subject;
}

/** 按服务端知识点 ID 查找或创建本地知识点，返回本地 id */
export async function upsertKpByRemote(subjectId: number, remoteId: string, name: string,
  description: string): Promise<number> {
  const r = await getStore().querySql(`SELECT id FROM knowledge_point WHERE remoteId = ${sqlStr(remoteId)}`);
  let localId = 0;
  try {
    if (r.goToNextRow()) {
      localId = r.getLong(r.getColumnIndex('id'));
    }
  } finally {
    r.close();
  }
  if (localId > 0) {
    const v: relationalStore.ValuesBucket = {
      'subjectId': subjectId, 'name': name, 'description': description
    };
    const p = new relationalStore.RdbPredicates('knowledge_point');
    p.equalTo('id', localId);
    await getStore().update(v, p);
    return localId;
  }
  const bucket: relationalStore.ValuesBucket = {
    'subjectId': subjectId,
    'name': name,
    'parentId': 0,
    'sortOrder': 0,
    'description': description,
    'remoteId': remoteId
  };
  return await getStore().insert('knowledge_point', bucket);
}

/** 按服务端知识点 ID 查本地知识点 */
export async function getKpByRemoteId(remoteId: string): Promise<KnowledgePoint | undefined> {
  const r = await getStore().querySql(
    `SELECT id, subjectId, name, parentId, sortOrder, description, remoteId
     FROM knowledge_point WHERE remoteId = ${sqlStr(remoteId)}`);
  let kp: KnowledgePoint | undefined = undefined;
  try {
    if (r.goToNextRow()) {
      kp = new KnowledgePoint();
      kp.id = r.getLong(r.getColumnIndex('id'));
      kp.subjectId = r.getLong(r.getColumnIndex('subjectId'));
      kp.name = r.getString(r.getColumnIndex('name'));
      kp.parentId = r.getLong(r.getColumnIndex('parentId'));
      kp.sortOrder = r.getLong(r.getColumnIndex('sortOrder'));
      kp.description = r.getString(r.getColumnIndex('description'));
      kp.remoteId = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return kp;
}

/** 读取本地知识点对应的服务端 ID */
export async function getKpRemoteId(localId: number): Promise<string> {
  const r = await getStore().querySql(`SELECT remoteId FROM knowledge_point WHERE id = ${localId}`);
  let value = '';
  try {
    if (r.goToNextRow()) {
      value = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return value;
}

/** 某学科本地题库题量 */
export async function getQuestionCount(subjectId: number): Promise<number> {
  const r = await getStore().querySql(`SELECT COUNT(*) AS c FROM question WHERE subjectId = ${subjectId}`);
  let count = 0;
  try {
    if (r.goToNextRow()) {
      count = r.getLong(r.getColumnIndex('c'));
    }
  } finally {
    r.close();
  }
  return count;
}

/** 某个知识点关联的本地题量 */
export async function getQuestionCountByKp(kpId: number): Promise<number> {
  const r = await getStore().querySql(
    `SELECT COUNT(*) AS c FROM question_kp WHERE knowledgePointId = ${kpId}`);
  let count = 0;
  try {
    if (r.goToNextRow()) {
      count = r.getLong(r.getColumnIndex('c'));
    }
  } finally {
    r.close();
  }
  return count;
}

/** 按服务端题目 ID 查本地题目 */
export async function getQuestionByRemoteId(remoteId: string): Promise<Question | undefined> {
  const r = await getStore().querySql(
    `SELECT id, subjectId, type, content, options, answer, explanation, remoteId
     FROM question WHERE remoteId = ${sqlStr(remoteId)}`);
  let q: Question | undefined = undefined;
  try {
    if (r.goToNextRow()) {
      q = new Question();
      q.id = r.getLong(r.getColumnIndex('id'));
      q.subjectId = r.getLong(r.getColumnIndex('subjectId'));
      q.type = r.getLong(r.getColumnIndex('type'));
      q.content = r.getString(r.getColumnIndex('content'));
      q.options = r.getString(r.getColumnIndex('options'));
      q.answer = r.getString(r.getColumnIndex('answer'));
      q.explanation = r.getString(r.getColumnIndex('explanation'));
      q.remoteId = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return q;
}

/** 读取本地题目对应的服务端 ID */
export async function getQuestionRemoteId(localId: number): Promise<string> {
  const r = await getStore().querySql(`SELECT remoteId FROM question WHERE id = ${localId}`);
  let value = '';
  try {
    if (r.goToNextRow()) {
      value = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return value;
}

/** 按服务端题目 ID 写入/更新本地题目，并维护知识点关联 */
export async function upsertQuestionByRemote(subjectId: number, remoteId: string, type: number,
  content: string, options: string, answer: string, explanation: string,
  kpLocalId: number): Promise<number> {
  const existing = await getQuestionByRemoteId(remoteId);
  let localId = 0;
  if (existing !== undefined) {
    localId = existing.id;
    const v: relationalStore.ValuesBucket = {
      'subjectId': subjectId, 'type': type, 'content': content,
      'options': options, 'answer': answer, 'explanation': explanation
    };
    const p = new relationalStore.RdbPredicates('question');
    p.equalTo('id', localId);
    await getStore().update(v, p);
  } else {
    const bucket: relationalStore.ValuesBucket = {
      'subjectId': subjectId,
      'type': type,
      'content': content,
      'options': options,
      'answer': answer,
      'explanation': explanation,
      'remoteId': remoteId
    };
    localId = await getStore().insert('question', bucket);
  }
  if (kpLocalId > 0) {
    const del = new relationalStore.RdbPredicates('question_kp');
    del.equalTo('questionId', localId);
    await getStore().delete(del);
    await insertQuestionKp(localId, kpLocalId);
  }
  return localId;
}

/** 按服务端计划任务 ID 写入/更新本地复习任务 */
export async function upsertReviewTaskByRemote(remoteId: string, kpLocalId: number, dueAt: number,
  stage: number, note: string, courseRemoteId: string): Promise<number> {
  const r = await getStore().querySql(`SELECT id FROM review_task WHERE remoteId = ${sqlStr(remoteId)}`);
  let localId = 0;
  try {
    if (r.goToNextRow()) {
      localId = r.getLong(r.getColumnIndex('id'));
    }
  } finally {
    r.close();
  }
  if (localId > 0) {
    const v: relationalStore.ValuesBucket = {
      'knowledgePointId': kpLocalId, 'dueAt': dueAt, 'stage': stage, 'note': note, 'courseRemoteId': courseRemoteId
    };
    const p = new relationalStore.RdbPredicates('review_task');
    p.equalTo('id', localId);
    await getStore().update(v, p);
    return localId;
  }
  const bucket: relationalStore.ValuesBucket = {
    'knowledgePointId': kpLocalId,
    'courseRemoteId': courseRemoteId,
    'dueAt': dueAt,
    'stage': stage,
    'createdAt': Date.now(),
    'note': note,
    'remoteId': remoteId
  };
  return await getStore().insert('review_task', bucket);
}

/** 读取本地复习任务对应的服务端 ID */
export async function getReviewTaskRemoteId(localId: number): Promise<string> {
  const r = await getStore().querySql(`SELECT remoteId FROM review_task WHERE id = ${localId}`);
  let value = '';
  try {
    if (r.goToNextRow()) {
      value = r.getString(r.getColumnIndex('remoteId'));
    }
  } finally {
    r.close();
  }
  return value;
}

/** 按服务端任务 ID 删除本地复习任务（服务端标记完成/删除后使用） */
export async function deleteReviewTaskByRemote(remoteId: string): Promise<void> {
  if (remoteId.length === 0) {
    return;
  }
  const p = new relationalStore.RdbPredicates('review_task');
  p.equalTo('remoteId', remoteId);
  await getStore().delete(p);
}

/** 新建本地任务并拿到服务端 ID 后回写，避免下次同步产生重复 */
export async function setReviewTaskRemoteId(localId: number, remoteId: string, course: string): Promise<void> {
  if (localId <= 0 || remoteId.length === 0) {
    return;
  }
  const v: relationalStore.ValuesBucket = { 'remoteId': remoteId, 'courseRemoteId': course };
  const p = new relationalStore.RdbPredicates('review_task');
  p.equalTo('id', localId);
  await getStore().update(v, p);
}
