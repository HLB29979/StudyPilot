"""SQLite 仓储。

API 层只通过这个类读写数据，SQL 不外泄到路由里；后续如果要换
PostgreSQL 或给鸿蒙端做同步接口，改这一层即可。
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable

from core.ids import (
    PREFIX_ANSWER,
    PREFIX_COURSE,
    PREFIX_KNOWLEDGE,
    PREFIX_MATERIAL,
    PREFIX_QUESTION,
    PREFIX_TASK,
    new_id,
)
from core.mastery import AnswerRecord, VALID_LEVELS
from core.timeutil import utc_now_iso

TASK_STATUSES = ("pending", "done", "skipped")


def _row_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def _get(item: Any, name: str, default: Any = None) -> Any:
    """同时兼容 dict 与 dataclass 的字段读取。"""
    if isinstance(item, dict):
        return item.get(name, default)
    return getattr(item, name, default)


class Repository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ------------------------------------------------------------------
    # 课程
    # ------------------------------------------------------------------
    def create_course(self, title: str, subject: str = "", exam_date: str = "") -> dict:
        now = utc_now_iso()
        course_id = new_id(PREFIX_COURSE)
        self.conn.execute(
            "INSERT INTO courses(id, title, subject, exam_date, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (course_id, title.strip(), subject.strip(), exam_date.strip(), now, now),
        )
        return self.get_course(course_id)  # type: ignore[return-value]

    def get_course(self, course_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["material_count"] = self._count("materials", course_id)
        data["knowledge_count"] = self._count("knowledge_points", course_id)
        data["question_count"] = self._count("questions", course_id)
        return data

    def list_courses(self) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT c.*,
                   (SELECT COUNT(*) FROM materials m WHERE m.course_id = c.id) AS material_count,
                   (SELECT COUNT(*) FROM knowledge_points k WHERE k.course_id = c.id) AS knowledge_count,
                   (SELECT COUNT(*) FROM questions q WHERE q.course_id = c.id) AS question_count
            FROM courses c
            ORDER BY c.created_at DESC, c.id
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def touch_course(self, course_id: str) -> None:
        self.conn.execute(
            "UPDATE courses SET updated_at = ? WHERE id = ?", (utc_now_iso(), course_id)
        )

    def _count(self, table: str, course_id: str) -> int:
        row = self.conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE course_id = ?", (course_id,)
        ).fetchone()
        return int(row[0]) if row else 0

    # ------------------------------------------------------------------
    # 资料与来源段落
    # ------------------------------------------------------------------
    def create_material(
        self, course_id: str, filename: str, file_format: str, char_count: int
    ) -> dict:
        material_id = new_id(PREFIX_MATERIAL)
        self.conn.execute(
            "INSERT INTO materials(id, course_id, filename, format, char_count, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (material_id, course_id, filename, file_format, char_count, utc_now_iso()),
        )
        self.touch_course(course_id)
        return self.get_material(material_id)  # type: ignore[return-value]

    def get_material(self, material_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM materials WHERE id = ?", (material_id,)
        ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["segment_count"] = int(
            self.conn.execute(
                "SELECT COUNT(*) FROM source_segments WHERE material_id = ?", (material_id,)
            ).fetchone()[0]
        )
        return data

    def list_materials(self, course_id: str) -> list[dict]:
        rows = self.conn.execute(
            """
            SELECT m.*,
                   (SELECT COUNT(*) FROM source_segments s WHERE s.material_id = m.id) AS segment_count
            FROM materials m
            WHERE m.course_id = ?
            ORDER BY m.created_at DESC, m.id
            """,
            (course_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def update_material(
        self,
        material_id: str,
        status: str | None = None,
        error: str | None = None,
        meta: dict | None = None,
    ) -> dict | None:
        sets: list[str] = []
        params: list[Any] = []
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if error is not None:
            sets.append("error = ?")
            params.append(error)
        if meta is not None:
            sets.append("meta_json = ?")
            params.append(json.dumps(meta, ensure_ascii=False))
        if sets:
            params.append(material_id)
            self.conn.execute(f"UPDATE materials SET {', '.join(sets)} WHERE id = ?", params)
        return self.get_material(material_id)

    def add_source_segments(self, material_id: str, segments: Iterable[Any]) -> list[dict]:
        """写入来源段落，返回带自增 ID 的段落列表。"""
        saved: list[dict] = []
        offset = 0
        for segment in segments:
            text = (_get(segment, "text", "") or "").strip()
            if not text:
                continue
            label = _get(segment, "location_label", "") or "全文"
            page_no = _get(segment, "page_no")
            para_no = _get(segment, "para_no")
            start = offset
            end = start + len(text)
            offset = end + 2
            cursor = self.conn.execute(
                """
                INSERT INTO source_segments
                    (material_id, location_label, page_no, para_no, char_start, char_end, excerpt, text)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (material_id, label, page_no, para_no, start, end, text[:300], text),
            )
            saved.append(self.get_source_segment(int(cursor.lastrowid)))  # type: ignore[arg-type]
        return saved

    def get_source_segment(self, segment_id: int) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM source_segments WHERE id = ?", (segment_id,)
        ).fetchone()
        return _row_dict(row)

    # ------------------------------------------------------------------
    # 知识点、来源映射与关系
    # ------------------------------------------------------------------
    def find_kp_by_title(self, course_id: str, title_key: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM knowledge_points WHERE course_id = ? AND title_key = ?",
            (course_id, title_key),
        ).fetchone()
        return _row_dict(row)

    def knowledge_belongs(self, course_id: str, kp_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM knowledge_points WHERE id = ? AND course_id = ?",
            (kp_id, course_id),
        ).fetchone()
        return row is not None

    def create_knowledge_point(
        self,
        course_id: str,
        title: str,
        title_key: str,
        description: str = "",
        difficulty: int = 3,
    ) -> dict:
        kp_id = new_id(PREFIX_KNOWLEDGE)
        now = utc_now_iso()
        difficulty = max(1, min(5, int(difficulty)))
        self.conn.execute(
            """
            INSERT INTO knowledge_points
                (id, course_id, title, title_key, description, difficulty, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (kp_id, course_id, title, title_key, description, difficulty, now, now),
        )
        self.touch_course(course_id)
        return self.get_knowledge_point(kp_id)  # type: ignore[return-value]

    def get_knowledge_point(self, kp_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM knowledge_points WHERE id = ?", (kp_id,)
        ).fetchone()
        return _row_dict(row)

    def merge_knowledge_point(self, kp_id: str, description: str, difficulty: int) -> None:
        """重复概念合并：描述取更详细的，难度取平均。"""
        existing = self.get_knowledge_point(kp_id)
        if existing is None:
            raise ValueError(f"知识点不存在: {kp_id}")
        new_description = description if len(description) > len(existing["description"]) else existing["description"]
        old_difficulty = int(existing["difficulty"])
        new_difficulty = old_difficulty
        if int(difficulty) != old_difficulty:
            new_difficulty = int((old_difficulty + int(difficulty)) / 2 + 0.5)
        self.conn.execute(
            "UPDATE knowledge_points SET description = ?, difficulty = ?, updated_at = ? WHERE id = ?",
            (new_description, max(1, min(5, new_difficulty)), utc_now_iso(), kp_id),
        )

    def add_kp_source(
        self, kp_id: str, segment_id: int, material_id: str, source_hint: str = ""
    ) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO kp_sources(kp_id, segment_id, material_id, source_hint) "
            "VALUES (?, ?, ?, ?)",
            (kp_id, segment_id, material_id, source_hint),
        )
        if source_hint:
            self.conn.execute(
                "UPDATE kp_sources SET source_hint = ? WHERE kp_id = ? AND segment_id = ?",
                (source_hint, kp_id, segment_id),
            )

    def add_alias(self, course_id: str, material_id: str, alias: str, kp_id: str) -> None:
        self.conn.execute(
            """
            INSERT INTO kp_aliases(course_id, material_id, alias, kp_id)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(course_id, material_id, alias)
            DO UPDATE SET kp_id = excluded.kp_id
            """,
            (course_id, material_id, alias, kp_id),
        )

    def resolve_alias(self, course_id: str, material_id: str, alias: str) -> str | None:
        row = self.conn.execute(
            "SELECT kp_id FROM kp_aliases WHERE course_id = ? AND material_id = ? AND alias = ?",
            (course_id, material_id, alias),
        ).fetchone()
        return row["kp_id"] if row else None

    def add_relation(
        self, course_id: str, source_kp_id: str, target_kp_id: str, relation_type: str
    ) -> None:
        if source_kp_id == target_kp_id:
            return
        self.conn.execute(
            "INSERT OR IGNORE INTO relations(course_id, source_kp_id, target_kp_id, type) "
            "VALUES (?, ?, ?, ?)",
            (course_id, source_kp_id, target_kp_id, relation_type or "prerequisite"),
        )

    def list_knowledge(self, course_id: str) -> dict:
        rows = self.conn.execute(
            "SELECT * FROM knowledge_points WHERE course_id = ? ORDER BY created_at, id",
            (course_id,),
        ).fetchall()
        points = [dict(row) for row in rows]

        source_rows = self.conn.execute(
            """
            SELECT ks.kp_id, ks.segment_id, ks.material_id, ks.source_hint,
                   s.location_label, s.excerpt, m.filename AS material_name
            FROM kp_sources ks
            JOIN source_segments s ON s.id = ks.segment_id
            JOIN materials m ON m.id = ks.material_id
            JOIN knowledge_points kp ON kp.id = ks.kp_id
            WHERE kp.course_id = ?
            ORDER BY m.created_at, s.id
            """,
            (course_id,),
        ).fetchall()
        sources_by_kp: dict[str, list[dict]] = {}
        for row in source_rows:
            sources_by_kp.setdefault(row["kp_id"], []).append(
                {
                    "material_id": row["material_id"],
                    "material_name": row["material_name"],
                    "segment_id": row["segment_id"],
                    "location_label": row["location_label"],
                    "excerpt": row["excerpt"],
                    "source_hint": row["source_hint"],
                }
            )
        for point in points:
            point["sources"] = sources_by_kp.get(point["id"], [])

        relation_rows = self.conn.execute(
            "SELECT source_kp_id AS source, target_kp_id AS target, type "
            "FROM relations WHERE course_id = ? ORDER BY source_kp_id, target_kp_id",
            (course_id,),
        ).fetchall()

        return {
            "knowledge_points": points,
            "relations": [dict(row) for row in relation_rows],
        }

    # ------------------------------------------------------------------
    # 题目与作答
    # ------------------------------------------------------------------
    def save_questions(self, course_id: str, questions: Iterable[dict]) -> list[dict]:
        saved: list[dict] = []
        for item in questions:
            qid = str(item.get("id") or new_id(PREFIX_QUESTION))
            kp_id = item.get("knowledge_point_id")
            if kp_id is not None and not self.knowledge_belongs(course_id, kp_id):
                raise ValueError(f"知识点 {kp_id} 不属于课程 {course_id}")

            existing = self.get_question(qid)
            if existing and existing["course_id"] != course_id:
                raise ValueError(f"题目 {qid} 已属于其他课程")

            question = str(item.get("question") or "").strip()
            answer = str(item.get("answer") or "").strip()
            if not question or not answer:
                raise ValueError("题干和参考答案不能为空")

            options = item.get("options")
            options_json = json.dumps(options, ensure_ascii=False) if options is not None else None
            difficulty = max(1, min(5, int(item.get("difficulty", 3) or 3)))
            now = utc_now_iso()

            if existing:
                self.conn.execute(
                    """
                    UPDATE questions
                    SET kp_id = ?, type = ?, question = ?, options_json = ?,
                        answer = ?, explanation = ?, difficulty = ?
                    WHERE id = ?
                    """,
                    (
                        kp_id,
                        item.get("type") or "choice",
                        question,
                        options_json,
                        answer,
                        item.get("explanation"),
                        difficulty,
                        qid,
                    ),
                )
            else:
                self.conn.execute(
                    """
                    INSERT INTO questions
                        (id, course_id, kp_id, type, question, options_json,
                         answer, explanation, difficulty, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        qid,
                        course_id,
                        kp_id,
                        item.get("type") or "choice",
                        question,
                        options_json,
                        answer,
                        item.get("explanation"),
                        difficulty,
                        now,
                    ),
                )
            saved.append(self.get_question(qid))  # type: ignore[arg-type]
        if saved:
            self.touch_course(course_id)
        return saved

    def get_question(self, question_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM questions WHERE id = ?", (question_id,)
        ).fetchone()
        if row is None:
            return None
        data = dict(row)
        raw_options = data.pop("options_json", None)
        data["options"] = json.loads(raw_options) if raw_options else None
        return data

    def list_questions(self, course_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id FROM questions WHERE course_id = ? ORDER BY created_at, id",
            (course_id,),
        ).fetchall()
        return [self.get_question(row["id"]) for row in rows]  # type: ignore[list-item]

    def add_answer_event(
        self,
        course_id: str,
        question_id: str,
        kp_id: str,
        result: str,
        method: str,
        answered_at: str,
        client_event_id: str | None = None,
        attempt_id: str = "", position: int = 0, response: str = "",
        spent_seconds: int = 0, mode: int = 0,
    ) -> tuple[bool, dict]:
        """写入作答事件；同一 client_event_id 重复提交返回已有事件。"""
        if result not in ("correct", "incorrect"):
            raise ValueError(f"无效的作答结果: {result}")

        if client_event_id:
            existing = self.conn.execute(
                "SELECT * FROM answer_events WHERE course_id = ? AND client_event_id = ?",
                (course_id, client_event_id),
            ).fetchone()
            if existing is not None:
                return False, dict(existing)

        event_id = new_id(PREFIX_ANSWER)
        try:
            self.conn.execute(
                """
                INSERT INTO answer_events
                    (id, course_id, question_id, kp_id, result, method, answered_at, client_event_id,
                     attempt_id, position, response, spent_seconds, mode)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, course_id, question_id, kp_id, result, method, answered_at, client_event_id,
                 attempt_id, position, response, spent_seconds, mode),
            )
        except sqlite3.IntegrityError:
            # 并发重复提交：client_event_id 的唯一约束兜底
            if client_event_id:
                existing = self.conn.execute(
                    "SELECT * FROM answer_events WHERE course_id = ? AND client_event_id = ?",
                    (course_id, client_event_id),
                ).fetchone()
                if existing is not None:
                    return False, dict(existing)
            raise

        row = self.conn.execute("SELECT * FROM answer_events WHERE id = ?", (event_id,)).fetchone()
        return True, dict(row)  # type: ignore[arg-type]

    def list_answers(
        self, course_id: str, kp_id: str | None = None, limit: int = 100
    ) -> list[dict]:
        sql = "SELECT * FROM answer_events WHERE course_id = ?"
        params: list[Any] = [course_id]
        if kp_id:
            sql += " AND kp_id = ?"
            params.append(kp_id)
        sql += " ORDER BY answered_at DESC, rowid DESC LIMIT ?"
        params.append(max(1, min(limit, 1000)))
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def answer_records_by_kp(self, course_id: str) -> dict[str, list[AnswerRecord]]:
        rows = self.conn.execute(
            "SELECT kp_id, result, answered_at FROM answer_events "
            "WHERE course_id = ? ORDER BY answered_at ASC, rowid ASC",
            (course_id,),
        ).fetchall()
        grouped: dict[str, list[AnswerRecord]] = {}
        for row in rows:
            grouped.setdefault(row["kp_id"], []).append(
                AnswerRecord(result=row["result"], answered_at=row["answered_at"])
            )
        return grouped

    # ------------------------------------------------------------------
    # 掌握度人工修正
    # ------------------------------------------------------------------
    def set_override(self, course_id: str, kp_id: str, level: str, reason: str = "") -> dict:
        if level not in VALID_LEVELS:
            raise ValueError(f"无效的掌握度档位: {level}")
        self.conn.execute(
            """
            INSERT INTO mastery_overrides(course_id, kp_id, level, reason, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(course_id, kp_id)
            DO UPDATE SET level = excluded.level, reason = excluded.reason, updated_at = excluded.updated_at
            """,
            (course_id, kp_id, level, reason, utc_now_iso()),
        )
        return {
            "course_id": course_id,
            "kp_id": kp_id,
            "level": level,
            "reason": reason,
            "updated_at": utc_now_iso(),
        }

    def get_overrides(self, course_id: str) -> dict[str, dict]:
        rows = self.conn.execute(
            "SELECT * FROM mastery_overrides WHERE course_id = ?", (course_id,)
        ).fetchall()
        return {row["kp_id"]: dict(row) for row in rows}

    def delete_override(self, course_id: str, kp_id: str) -> bool:
        cursor = self.conn.execute(
            "DELETE FROM mastery_overrides WHERE course_id = ? AND kp_id = ?",
            (course_id, kp_id),
        )
        return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # 复习计划任务
    # ------------------------------------------------------------------
    def upsert_plan_tasks(
        self, course_id: str, tasks: Iterable[dict], manual: bool = False
    ) -> dict:
        """按任务 ID 合并；已人工调整的任务不会被生成内容覆盖。"""
        created = updated = skipped = 0
        task_ids: list[str] = []
        now = utc_now_iso()

        for task in tasks:
            task_id = str(task.get("id") or new_id(PREFIX_TASK))
            existing = self.get_plan_task(task_id)

            if existing is not None:
                if existing["course_id"] != course_id:
                    raise ValueError(f"任务 {task_id} 已属于其他课程")
                kp_id = task.get("kp_id")
                if kp_id is not None and not self.knowledge_belongs(course_id, kp_id):
                    raise ValueError(f"知识点 {kp_id} 不属于课程 {course_id}")
                if existing["manual"] and not manual:
                    skipped += 1
                    task_ids.append(task_id)
                    continue
                self._update_task_fields(task_id, task, manual=manual, now=now)
                updated += 1
            else:
                kp_id = task.get("kp_id")
                if kp_id is not None and not self.knowledge_belongs(course_id, kp_id):
                    raise ValueError(f"知识点 {kp_id} 不属于课程 {course_id}")
                self.conn.execute(
                    """
                    INSERT INTO plan_tasks
                        (id, course_id, kp_id, task_date, title, status, manual, updated_at, due_at, stage)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        course_id,
                        kp_id,
                        str(task.get("task_date") or ""),
                        str(task.get("title") or ""),
                        str(task.get("status") or "pending"),
                        1 if manual else 0,
                        now,
                        task.get("due_at"),
                        task.get("stage", 0),
                    ),
                )
                created += 1
            task_ids.append(task_id)

        if task_ids:
            self.touch_course(course_id)
        return {
            "created": created,
            "updated": updated,
            "skipped": skipped,
            "tasks": [self.get_plan_task(task_id) for task_id in task_ids],
        }

    def _update_task_fields(
        self, task_id: str, task: dict, manual: bool, now: str
    ) -> None:
        sets: list[str] = ["manual = ?", "updated_at = ?"]
        params: list[Any] = [1 if manual else 0, now]
        if "task_date" in task and task.get("due_at") is None:
            # 旧客户端只改日期时，原时间戳不能覆盖新日期。
            sets.append("due_at = CASE WHEN task_date = ? THEN due_at ELSE NULL END")
            params.append(task["task_date"])
        for field_name in ("kp_id", "task_date", "title", "status", "due_at", "stage"):
            if field_name in task and task[field_name] is not None:
                sets.append(f"{field_name} = ?")
                params.append(task[field_name])
        params.append(task_id)
        self.conn.execute(f"UPDATE plan_tasks SET {', '.join(sets)} WHERE id = ?", params)

    def get_plan_task(self, task_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM plan_tasks WHERE id = ?", (task_id,)).fetchone()
        return _row_dict(row)

    def list_plan_tasks(
        self,
        course_id: str,
        status: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict]:
        sql = "SELECT * FROM plan_tasks WHERE course_id = ?"
        params: list[Any] = [course_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if date_from:
            sql += " AND task_date >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND task_date <= ?"
            params.append(date_to)
        sql += " ORDER BY task_date, id"
        return [dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def update_plan_task(self, course_id: str, task_id: str, fields: dict) -> dict | None:
        existing = self.get_plan_task(task_id)
        if existing is None or existing["course_id"] != course_id:
            return None
        if "status" in fields and fields["status"] not in TASK_STATUSES:
            raise ValueError(f"无效的任务状态: {fields['status']}")
        if "kp_id" in fields and fields["kp_id"] is not None:
            if not self.knowledge_belongs(course_id, fields["kp_id"]):
                raise ValueError(f"知识点 {fields['kp_id']} 不属于课程 {course_id}")
        self._update_task_fields(task_id, fields, manual=True, now=utc_now_iso())
        self.touch_course(course_id)
        return self.get_plan_task(task_id)
