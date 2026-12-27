"""SQLite 持久化：建表、连接与事务。

课设原型原先所有数据都在前端内存里，重启即丢。这里补一个单文件
SQLite 库，作为服务端的数据底座：课程、资料、来源段落、知识点、
题目的知识点归属、作答事件、掌握度人工修正、计划任务都能落盘。

数据库路径可用环境变量 ``STUDYPILOT_DB`` 覆盖，测试时指向临时文件。
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

# backend/data/studypilot.db（默认）
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "studypilot.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS courses (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    subject     TEXT NOT NULL DEFAULT '',
    exam_date   TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS materials (
    id          TEXT PRIMARY KEY,
    course_id   TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    filename    TEXT NOT NULL,
    format      TEXT NOT NULL DEFAULT '',
    char_count  INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'pending',   -- pending/parsed/extracted/failed
    error       TEXT NOT NULL DEFAULT '',
    meta_json   TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_materials_course ON materials(course_id);

-- 来源段落：知识点「来自哪份文件、哪一页/哪一段」的依据
CREATE TABLE IF NOT EXISTS source_segments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id     TEXT NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    location_label  TEXT NOT NULL,                 -- 第3页 / 第12段 / 表格1
    page_no         INTEGER,
    para_no         INTEGER,
    char_start      INTEGER NOT NULL DEFAULT 0,
    char_end        INTEGER NOT NULL DEFAULT 0,
    excerpt         TEXT NOT NULL DEFAULT '',      -- 展示用摘录
    text            TEXT NOT NULL DEFAULT ''       -- 提取与复核用的原文
);
CREATE INDEX IF NOT EXISTS idx_segments_material ON source_segments(material_id);

CREATE TABLE IF NOT EXISTS knowledge_points (
    id          TEXT PRIMARY KEY,
    course_id   TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    title_key   TEXT NOT NULL,                     -- 归一化标题，用于跨资料去重
    description TEXT NOT NULL DEFAULT '',
    difficulty  INTEGER NOT NULL DEFAULT 3,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE(course_id, title_key)
);
CREATE INDEX IF NOT EXISTS idx_kp_course ON knowledge_points(course_id);

-- 知识点 ↔ 来源段落
CREATE TABLE IF NOT EXISTS kp_sources (
    kp_id       TEXT NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    segment_id  INTEGER NOT NULL REFERENCES source_segments(id) ON DELETE CASCADE,
    material_id TEXT NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    source_hint TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (kp_id, segment_id)
);
CREATE INDEX IF NOT EXISTS idx_kp_sources_segment ON kp_sources(segment_id);

-- 旧 ID 映射：大模型每次返回的 k1/k2 按「资料 + 分段」记入别名
CREATE TABLE IF NOT EXISTS kp_aliases (
    course_id   TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    material_id TEXT NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    alias       TEXT NOT NULL,                     -- 如 c0:k1
    kp_id       TEXT NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    PRIMARY KEY (course_id, material_id, alias)
);
CREATE INDEX IF NOT EXISTS idx_kp_aliases_kp ON kp_aliases(kp_id);

CREATE TABLE IF NOT EXISTS relations (
    course_id     TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    source_kp_id  TEXT NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    target_kp_id  TEXT NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    type          TEXT NOT NULL DEFAULT 'prerequisite',
    PRIMARY KEY (course_id, source_kp_id, target_kp_id, type)
);

CREATE TABLE IF NOT EXISTS questions (
    id          TEXT PRIMARY KEY,
    course_id   TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    kp_id       TEXT REFERENCES knowledge_points(id) ON DELETE SET NULL,
    type        TEXT NOT NULL,
    question    TEXT NOT NULL,
    options_json TEXT,
    answer      TEXT NOT NULL,
    explanation TEXT,
    difficulty  INTEGER NOT NULL DEFAULT 3,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_questions_course ON questions(course_id);
CREATE INDEX IF NOT EXISTS idx_questions_kp ON questions(kp_id);

-- 作答事件：事件 ID 唯一，客户端重复提交同一事件只计一次
CREATE TABLE IF NOT EXISTS answer_events (
    id              TEXT PRIMARY KEY,
    course_id       TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    question_id     TEXT NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    kp_id           TEXT NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    result          TEXT NOT NULL CHECK(result IN ('correct', 'incorrect')),
    method          TEXT NOT NULL DEFAULT 'auto',  -- auto / self
    answered_at     TEXT NOT NULL,
    client_event_id TEXT,
    attempt_id      TEXT NOT NULL DEFAULT '',
    position        INTEGER NOT NULL DEFAULT 0,
    response        TEXT NOT NULL DEFAULT '',
    spent_seconds   INTEGER NOT NULL DEFAULT 0,
    mode            INTEGER NOT NULL DEFAULT 0,
    UNIQUE(course_id, client_event_id)
);
CREATE INDEX IF NOT EXISTS idx_answers_kp ON answer_events(course_id, kp_id, answered_at);

-- 掌握度人工修正：与自动计算分开存，重置时删掉这行即可
CREATE TABLE IF NOT EXISTS mastery_overrides (
    course_id   TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    kp_id       TEXT NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    level       TEXT NOT NULL CHECK(level IN ('insufficient', 'unmastered', 'fuzzy', 'mastered')),
    reason      TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (course_id, kp_id)
);

CREATE TABLE IF NOT EXISTS plan_tasks (
    id          TEXT PRIMARY KEY,
    course_id   TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    kp_id       TEXT REFERENCES knowledge_points(id) ON DELETE SET NULL,
    task_date   TEXT NOT NULL,                     -- YYYY-MM-DD
    due_at      INTEGER,                           -- UTC 毫秒，旧任务只有日期
    stage       INTEGER NOT NULL DEFAULT 0,
    title       TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',   -- pending/done/skipped
    manual      INTEGER NOT NULL DEFAULT 0,        -- 1=用户调整过，生成内容不能覆盖
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_course_date ON plan_tasks(course_id, task_date);
"""


def database_path() -> Path:
    """返回当前生效的数据库路径（每次调用都读环境变量，便于测试覆盖）。"""
    return Path(os.environ.get("STUDYPILOT_DB", str(DEFAULT_DB_PATH)))


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """打开一个连接并启用外键约束。"""
    target = Path(path) if path is not None else database_path()
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """事务边界：正常退出提交，异常回滚。"""
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: str | Path | None = None) -> None:
    """建表（幂等）。应用启动与测试夹具都会调用。"""
    target = Path(path) if path is not None else database_path()
    with db_session(target) as conn:
        if str(target) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA_SQL)
        events = {row["name"] for row in conn.execute("PRAGMA table_info(answer_events)")}
        for name in ("attempt_id", "position", "response", "spent_seconds", "mode"):
            if name not in events:
                spec = "TEXT NOT NULL DEFAULT ''" if name in ("attempt_id", "response") else "INTEGER NOT NULL DEFAULT 0"
                conn.execute(f"ALTER TABLE answer_events ADD COLUMN {name} {spec}")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(plan_tasks)")}
        if "due_at" not in columns:
            conn.execute("ALTER TABLE plan_tasks ADD COLUMN due_at INTEGER")
        if "stage" not in columns:
            conn.execute("ALTER TABLE plan_tasks ADD COLUMN stage INTEGER NOT NULL DEFAULT 0")


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI 依赖：每个请求一个连接。"""
    with db_session() as conn:
        yield conn
