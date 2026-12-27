/**
 * 服务端数据底座（/api/courses 系列）的传输模型。
 * 与 model/Knowledge.ets 区别：这里只放客户端页面真正用到的字段。
 */

/** 服务端生成的题目 */
export interface RemoteQuestion {
  id: string;
  type: string; // choice / fill / short / essay
  question: string;
  options?: string[] | null;
  answer: string;
  explanation?: string | null;
  difficulty: number;
  knowledge_point_id?: string | null;
}

/** POST /api/courses/{id}/exercise/generate 的请求体 */
export interface CourseExerciseRequest {
  kp_id?: string;
  types: string[];
  difficulty: string;
  count: number;
  focus: string; // auto / all
}

/** POST /api/courses/{id}/exercise/generate 的响应 */
export interface CourseExerciseResponse {
  subject: string;
  questions: RemoteQuestion[];
  saved: number;
}

/** 提交作答 */
export interface PastAnswer {
  attempt_id: string;
  position: number;
  question_id: string;
  response: string;
  result: string;
  answered_at: string;
  mode: number;
  spent_seconds: number;
}

export interface AnswerInput {
  attempt_id?: string;
  position?: number;
  spent_seconds?: number;
  mode?: number;
  question_id: string;
  response: string;
  self_result?: string; // correct / incorrect，简答题自评
  client_event_id?: string;
  answered_at?: string;
}

export interface AnswerBatch {
  answers: AnswerInput[];
}

export interface AnswerSubmitBody {
  answers: AnswerInput[];
}

/** 掌握度 */
export interface RecentEvent {
  result: string;
  answered_at: string;
}
export interface MasteryPoint {
  recent: RecentEvent[];
  kp_id: string;
  title: string;
  level: string; // insufficient / unmastered / fuzzy / mastered
  label: string;
  source: string; // auto / manual
  rule: string;
  computed_level: string;
  answer_count: number;
  correct_count: number;
  error_count: number;
  consecutive_correct: number;
  last_answered_at?: string | null;
  override_reason?: string | null;
}

export interface ProfileSummary {
  total: number;
  mastered: number;
  fuzzy: number;
  unmastered: number;
  insufficient: number;
  answered_points: number;
}

export interface WeakPoint {
  kp_id: string;
  title: string;
  level: string;
  label: string;
  last_answered_at?: string | null;
}

/** GET /api/courses/{id}/profile */
export interface ProfileResponse {
  course_id: string;
  generated_at: string;
  summary: ProfileSummary;
  weak_points: WeakPoint[];
  points: MasteryPoint[];
}

/** 复习计划任务 */
export interface RemotePlanTask {
  due_at?: number | null;
  stage?: number;
  id: string;
  course_id: string;
  kp_id?: string | null;
  task_date: string; // YYYY-MM-DD
  title: string;
  status: string; // pending / done / skipped
  manual: number;
  updated_at: string;
}

export interface PlanTaskInput {
  due_at?: number;
  stage?: number;
  id?: string;
  kp_id?: string | null;
  task_date: string;
  title: string;
  status: string;
}

export interface PlanTaskBatch {
  tasks: PlanTaskInput[];
  manual?: boolean;
  exam_date?: string;
}

export interface PlanTaskUpdate {
  due_at?: number;
  stage?: number;
  task_date?: string;
  title?: string;
  status?: string;
  kp_id?: string;
}

/** POST/PUT 计划任务的返回 */
export interface PlanBatchResult {
  created: number;
  updated: number;
  skipped: number;
  tasks: (RemotePlanTask | null)[];
}

/** 作答结果（只取页面需要的部分） */
export interface AnswerOutcome {
  question_id: string;
  kp_id: string;
  result: string;
  mastery?: MasteryPoint;
}
