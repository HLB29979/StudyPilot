"""把作答记录、人工修正组装成画像视图。"""

from __future__ import annotations

from core.mastery import LEVEL_LABELS, LEVEL_PRIORITY, compute_mastery, is_weak
from core.timeutil import utc_now_iso
from store.repository import Repository


def build_mastery_point(
    repo: Repository,
    course_id: str,
    kp: dict,
    records,
    overrides: dict[str, dict],
    recent_limit: int = 3,
) -> dict:
    state = compute_mastery(records)
    override = overrides.get(kp["id"])
    level = override["level"] if override else state.level
    return {
        "kp_id": kp["id"],
        "title": kp["title"],
        "level": level,
        "label": LEVEL_LABELS[level],
        "source": "manual" if override else "auto",
        "rule": (override.get("reason") or "人工修正") if override else state.rule,
        "computed_level": state.level,
        "answer_count": state.answer_count,
        "correct_count": state.correct_count,
        "error_count": state.error_count,
        "consecutive_correct": state.consecutive_correct,
        "last_answered_at": state.last_answered_at,
        "override_reason": override.get("reason") if override else None,
        "recent": repo.list_answers(course_id, kp_id=kp["id"], limit=recent_limit),
    }


def build_profile(repo: Repository, course_id: str) -> dict:
    knowledge = repo.list_knowledge(course_id)
    records = repo.answer_records_by_kp(course_id)
    overrides = repo.get_overrides(course_id)

    points = [
        build_mastery_point(repo, course_id, kp, records.get(kp["id"], []), overrides)
        for kp in knowledge["knowledge_points"]
    ]

    summary = {
        "total": len(points),
        "mastered": sum(1 for p in points if p["level"] == "mastered"),
        "fuzzy": sum(1 for p in points if p["level"] == "fuzzy"),
        "unmastered": sum(1 for p in points if p["level"] == "unmastered"),
        "insufficient": sum(1 for p in points if p["level"] == "insufficient"),
        "answered_points": sum(1 for p in points if p["answer_count"] > 0),
    }

    weak_points = [
        {
            "kp_id": p["kp_id"],
            "title": p["title"],
            "level": p["level"],
            "label": p["label"],
            "last_answered_at": p["last_answered_at"],
        }
        for p in points
        if is_weak(p["level"])
    ]
    # 先按最近作答倒序，再按档位稳定排序：未掌握在前，组内最近在前
    weak_points.sort(key=lambda item: item["last_answered_at"] or "", reverse=True)
    weak_points.sort(key=lambda item: LEVEL_PRIORITY[item["level"]])

    return {
        "course_id": course_id,
        "generated_at": utc_now_iso(),
        "summary": summary,
        "weak_points": weak_points,
        "points": points,
    }
