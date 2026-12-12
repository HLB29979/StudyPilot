"""时间工具。

数据库统一存 UTC ISO 8601 字符串；客户端展示时再转本地时区。
ISO 字符串按字典序排序即时间顺序，掌握度计算依赖这一点。
"""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
