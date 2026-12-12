/** 与后端 /api/courses 系列接口对应的数据模型。 */

export interface Course {
  id: string;
  title: string;
  subject: string;
  exam_date: string;
  created_at: string;
  updated_at: string;
  material_count: number;
  knowledge_count: number;
  question_count: number;
}

export interface CourseCreate {
  title: string;
  subject?: string;
  exam_date?: string;
}

export interface Material {
  id: string;
  course_id: string;
  filename: string;
  format: string;
  char_count: number;
  status: string;
  error: string;
  created_at: string;
  segment_count: number;
  meta_json?: string;
}

export interface SourceRef {
  material_id: string;
  material_name: string;
  segment_id: number;
  location_label: string;
  excerpt: string;
  source_hint: string;
}

export interface KnowledgePoint {
  id: string;
  title: string;
  description: string;
  difficulty: number;
  created_at: string;
  updated_at: string;
  sources: SourceRef[];
}

export interface Relation {
  source: string;
  target: string;
  type: string;
}

export interface KnowledgeGraph {
  course_id: string;
  knowledge_points: KnowledgePoint[];
  relations: Relation[];
}

export interface IngestResult {
  material: Material;
  created: number;
  merged: number;
  relations: number;
  chunks_total: number;
  chunks_processed: number;
  truncated: boolean;
  warnings: string[];
}

export interface SelectedFile {
  path: string;
  name: string;
  size: number;
  ext: string;
}

export interface CourseRouteParams {
  courseId: string;
  title: string;
}

export interface ApiErrorBody {
  detail?: string;
}
