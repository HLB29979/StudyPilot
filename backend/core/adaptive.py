"""根据掌握度分配题量。

规则：未掌握 > 模糊 > 样本不足 > 掌握。总题量有限时先保证每个
薄弱点至少一道，再按权重用「最大余数法」分配余量，结果确定、
可复现，便于测试报告里写预期值。
"""

from __future__ import annotations

from typing import Iterable, Mapping

from .mastery import LEVEL_PRIORITY

LEVEL_WEIGHTS = {
    "unmastered": 4,
    "fuzzy": 3,
    "insufficient": 2,
    "mastered": 1,
}

LEVEL_DIFFICULTY_HINT = {
    "unmastered": "基础题（1-2 级），先把概念补牢",
    "fuzzy": "中等题（2-3 级），帮助学生稳定正确率",
    "insufficient": "中等题（2-3 级），先积累作答样本",
    "mastered": "提高题（3-4 级），保持熟练度",
}


def allocate_questions(
    count: int,
    kp_ids: Iterable[str],
    levels: Mapping[str, str] | None = None,
) -> dict[str, int]:
    """把 ``count`` 道题分给知识点，返回 ``{kp_id: 题数}``。

    ``levels`` 缺省时按「样本不足」处理，即均匀分配。
    """
    levels = levels or {}
    ids = list(dict.fromkeys(kp_ids))
    if count <= 0 or not ids:
        return {}

    alloc = {kp_id: 0 for kp_id in ids}

    # 第一轮：薄弱点保底各一道
    weak_order = sorted(
        (kp_id for kp_id in ids if levels.get(kp_id) in ("unmastered", "fuzzy")),
        key=lambda kp_id: (LEVEL_PRIORITY[levels[kp_id]], kp_id),
    )
    for kp_id in weak_order:
        if sum(alloc.values()) >= count:
            break
        alloc[kp_id] += 1

    remaining = count - sum(alloc.values())
    if remaining <= 0:
        return {kp_id: n for kp_id, n in alloc.items() if n > 0}

    weights = {
        kp_id: LEVEL_WEIGHTS.get(levels.get(kp_id, "insufficient"), 2)
        for kp_id in ids
    }
    total_weight = sum(weights.values())
    raw = {kp_id: remaining * weights[kp_id] / total_weight for kp_id in ids}
    base = {kp_id: int(raw[kp_id]) for kp_id in ids}
    left = remaining - sum(base.values())

    # 余数大的先拿；并列时权重大的优先；再并列按 ID 保证稳定
    order = sorted(
        ids,
        key=lambda kp_id: (-(raw[kp_id] - base[kp_id]), -weights[kp_id], kp_id),
    )
    for kp_id in order[:left]:
        base[kp_id] += 1

    for kp_id in ids:
        alloc[kp_id] += base[kp_id]
    return {kp_id: n for kp_id, n in alloc.items() if n > 0}


def weak_point_ids(
    kp_ids: Iterable[str],
    levels: Mapping[str, str] | None = None,
) -> list[str]:
    """按「未掌握 → 模糊」返回薄弱知识点 ID。"""
    levels = levels or {}
    weak = [kp_id for kp_id in kp_ids if levels.get(kp_id) in ("unmastered", "fuzzy")]
    return sorted(weak, key=lambda kp_id: (LEVEL_PRIORITY[levels[kp_id]], kp_id))


def difficulty_hint(level: str) -> str:
    return LEVEL_DIFFICULTY_HINT.get(level, LEVEL_DIFFICULTY_HINT["insufficient"])
