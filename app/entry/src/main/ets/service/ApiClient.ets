import { http } from '@kit.NetworkKit';
import { util } from '@kit.ArkTS';
import { getBaseUrl } from '../common/Config';
import {
  ApiErrorBody,
  Course,
  CourseCreate,
  IngestResult,
  KnowledgeGraph,
  Material,
  SelectedFile
} from '../model/Knowledge';
import {
  AnswerInput,
  AnswerSubmitBody,
  CourseExerciseRequest,
  CourseExerciseResponse,
  PlanBatchResult,
  PlanTaskBatch,
  PlanTaskInput,
  PlanTaskUpdate,
  ProfileResponse,
  RemotePlanTask
} from '../model/Remote';
import { FileService } from './FileService';

export class ApiError extends Error {
  code: number;

  constructor(code: number, message: string) {
    super(message);
    this.code = code;
  }
}

function joinUrl(path: string): string {
  return getBaseUrl() + path;
}

function buildError(code: number, body: string): ApiError {
  let message: string = `请求失败（HTTP ${code}）`;
  if (body.length > 0) {
    try {
      const parsed = JSON.parse(body) as ApiErrorBody;
      if (typeof parsed.detail === 'string' && parsed.detail.length > 0) {
        message = parsed.detail;
      } else {
        message = body.substring(0, 200);
      }
    } catch (err) {
      message = body.substring(0, 200);
    }
  }
  return new ApiError(code, message);
}

async function requestText(
  method: http.RequestMethod,
  path: string,
  body?: string
): Promise<string> {
  const client = http.createHttp();
  try {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    const options: http.HttpRequestOptions = {
      method: method,
      header: headers,
      connectTimeout: 15000,
      readTimeout: 180000,
      expectDataType: http.HttpDataType.STRING
    };
    if (body !== undefined) {
      options.extraData = body;
    }
    const response = await client.request(joinUrl(path), options);
    const text: string = response.result as string;
    if (response.responseCode >= 200 && response.responseCode < 300) {
      return text;
    }
    throw buildError(response.responseCode, text);
  } finally {
    client.destroy();
  }
}

async function requestBytes(
  path: string,
  body: ArrayBuffer,
  contentType: string
): Promise<string> {
  const client = http.createHttp();
  try {
    const headers: Record<string, string> = { 'Content-Type': contentType };
    const options: http.HttpRequestOptions = {
      method: http.RequestMethod.POST,
      header: headers,
      extraData: body,
      connectTimeout: 15000,
      readTimeout: 180000,
      expectDataType: http.HttpDataType.STRING
    };
    const response = await client.request(joinUrl(path), options);
    const text: string = response.result as string;
    if (response.responseCode >= 200 && response.responseCode < 300) {
      return text;
    }
    throw buildError(response.responseCode, text);
  } finally {
    client.destroy();
  }
}

function asciiFilename(name: string): string {
  let out: string = '';
  for (let i = 0; i < name.length; i++) {
    const code: number = name.charCodeAt(i);
    const ch: string = name.charAt(i);
    if (code >= 32 && code < 127 && ch !== '"') {
      out += ch;
    } else {
      out += '_';
    }
  }
  return out.length > 0 ? out : 'upload.bin';
}

function buildMultipart(boundary: string, filename: string, bytes: ArrayBuffer): ArrayBuffer {
  const encoder = new util.TextEncoder();
  const safeName: string = asciiFilename(filename);
  const encodedName: string = encodeURIComponent(filename);
  const head: string =
    `--${boundary}\r\n` +
    `Content-Disposition: form-data; name="file"; filename="${safeName}"; ` +
    `filename*=UTF-8''${encodedName}\r\n` +
    `Content-Type: application/octet-stream\r\n\r\n`;
  const tail: string = `\r\n--${boundary}--\r\n`;
  const headBytes: Uint8Array = encoder.encodeInto(head);
  const tailBytes: Uint8Array = encoder.encodeInto(tail);

  const body = new Uint8Array(headBytes.length + bytes.byteLength + tailBytes.length);
  body.set(headBytes, 0);
  body.set(new Uint8Array(bytes), headBytes.length);
  body.set(tailBytes, headBytes.length + bytes.byteLength);
  return body.buffer;
}

export class ApiClient {
  static async ping(): Promise<boolean> {
    const client = http.createHttp();
    try {
      const options: http.HttpRequestOptions = {
        method: http.RequestMethod.GET,
        connectTimeout: 4000,
        readTimeout: 4000,
        expectDataType: http.HttpDataType.STRING
      };
      const response = await client.request(joinUrl('/'), options);
      return response.responseCode >= 200 && response.responseCode < 300;
    } catch (err) {
      return false;
    } finally {
      client.destroy();
    }
  }

  static async listCourses(): Promise<Course[]> {
    const text: string = await requestText(http.RequestMethod.GET, '/api/courses');
    return JSON.parse(text) as Course[];
  }

  static async createCourse(payload: CourseCreate): Promise<Course> {
    const text: string = await requestText(
      http.RequestMethod.POST,
      '/api/courses',
      JSON.stringify(payload)
    );
    return JSON.parse(text) as Course;
  }

  static async listMaterials(courseId: string): Promise<Material[]> {
    const text: string = await requestText(
      http.RequestMethod.GET,
      `/api/courses/${courseId}/materials`
    );
    return JSON.parse(text) as Material[];
  }

  static async getKnowledge(courseId: string): Promise<KnowledgeGraph> {
    const text: string = await requestText(
      http.RequestMethod.GET,
      `/api/courses/${courseId}/knowledge`
    );
    return JSON.parse(text) as KnowledgeGraph;
  }

  static async uploadMaterial(
    courseId: string,
    file: SelectedFile,
    demo: boolean
  ): Promise<IngestResult> {
    const bytes: ArrayBuffer = FileService.readBytes(file.path);
    const boundary: string = `----StudyPilot${Date.now()}`;
    const body: ArrayBuffer = buildMultipart(boundary, file.name, bytes);
    const query: string = demo ? '?demo=true' : '';
    const text: string = await requestBytes(
      `/api/courses/${courseId}/materials${query}`,
      body,
      `multipart/form-data; boundary=${boundary}`
    );
    return JSON.parse(text) as IngestResult;
  }

  /** 按学习者画像生成一组选择题，并落库到服务端题库 */
  static async generateCourseExercise(
    courseId: string,
    count: number,
    focus: string = 'auto'
  ): Promise<CourseExerciseResponse> {
    const payload: CourseExerciseRequest = {
      types: ['choice'],
      difficulty: 'mixed',
      count: count,
      focus: focus
    };
    const text: string = await requestText(
      http.RequestMethod.POST,
      `/api/courses/${courseId}/exercise/generate`,
      JSON.stringify(payload)
    );
    return JSON.parse(text) as CourseExerciseResponse;
  }

  /** 提交一批作答，服务端据此更新掌握度画像 */
  static async submitAnswers(courseId: string, answers: AnswerInput[]): Promise<string> {
    const payload: AnswerSubmitBody = { answers: answers };
    return await requestText(
      http.RequestMethod.POST,
      `/api/courses/${courseId}/answers`,
      JSON.stringify(payload)
    );
  }

  /** 读取服务端复习计划任务 */
  static async listPlanTasks(courseId: string): Promise<RemotePlanTask[]> {
    const text: string = await requestText(
      http.RequestMethod.GET,
      `/api/courses/${courseId}/plan/tasks`
    );
    return JSON.parse(text) as RemotePlanTask[];
  }

  /** 批量写入/合并复习计划任务 */
  static async createPlanTasks(
    courseId: string,
    tasks: PlanTaskInput[],
    manual: boolean = false
  ): Promise<PlanBatchResult> {
    const payload: PlanTaskBatch = { tasks: tasks, manual: manual };
    const text: string = await requestText(
      http.RequestMethod.POST,
      `/api/courses/${courseId}/plan/tasks`,
      JSON.stringify(payload)
    );
    return JSON.parse(text) as PlanBatchResult;
  }

  /** 调整单个计划任务（改期/完成/跳过）；后端同时接受 PATCH 和 PUT */
  static async updatePlanTask(
    courseId: string,
    taskId: string,
    fields: PlanTaskUpdate
  ): Promise<RemotePlanTask> {
    const text: string = await requestText(
      http.RequestMethod.PUT,
      `/api/courses/${courseId}/plan/tasks/${taskId}`,
      JSON.stringify(fields)
    );
    return JSON.parse(text) as RemotePlanTask;
  }

  /** 删除计划任务 */
  static async deletePlanTask(courseId: string, taskId: string): Promise<void> {
    await requestText(
      http.RequestMethod.DELETE,
      `/api/courses/${courseId}/plan/tasks/${taskId}`
    );
  }

  /** 读取学习者画像（掌握度、薄弱点、判断依据） */
  static async getProfile(courseId: string): Promise<ProfileResponse> {
    const text: string = await requestText(
      http.RequestMethod.GET,
      `/api/courses/${courseId}/profile`
    );
    return JSON.parse(text) as ProfileResponse;
  }
}
