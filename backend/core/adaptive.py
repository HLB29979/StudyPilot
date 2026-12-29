"""根据掌握度分配题量。

规则：未掌握 > 模糊 > 待评估 > 掌握。总题量有限时先保证每个
薄弱点至少一道，再按权重用「最大余数法」分配余量，结果确定、
可复现，便于测试报告里写预期值。
"""

from __future__ import annotations

from typing import Iterable, Mapping

from .mastery import LEVEL_PRIORITY # 复用掌握度优先级：未掌握→模糊→待评估→掌握

# 剩余题量的分配权重
LEVEL_WEIGHTS = {
    "unmastered": 4,   # 未掌握
    "fuzzy": 3,        # 模糊
    "insufficient": 2, # 待评估
    "mastered": 1,     # 掌握
}

LEVEL_DIFFICULTY_HINT = {
    "unmastered": "基础题（1-2 级），先把概念补牢",
    "fuzzy": "中等题（2-3 级），帮助学生稳定正确率",
    "insufficient": "中等题（2-3 级），先积累作答样本",
    "mastered": "提高题（3-4 级），保持熟练度",
}


def allocate_questions(
    count: int,                                # count：总共计划出多少道题
    kp_ids: Iterable[str],                     # kp_ids：参与分配的知识点 ID 集合
    levels: Mapping[str, str] | None = None,   # levels：{知识点ID: 掌握档位}
) -> dict[str, int]:
    """
    把 ``count`` 道题分给知识点，返回 ``{kp_id: 题数}``。
       ``levels`` 缺省时按「待评估」处理，即均匀分配。
    """
    levels = levels or {}
    # dict.fromkeys 会保留每个 ID 第一次出现的顺序，并去掉重复项
    ids = list(dict.fromkeys(kp_ids))
    # 没有题量或没有知识点，直接返回空配额
    if count <= 0 or not ids:
        return {}
    # 每个知识点先初始化为 0 题
    alloc = {kp_id: 0 for kp_id in ids}

    # 第一轮：薄弱点（未掌握+模糊）保底各一道
    weak_order = sorted(
        (kp_id for kp_id in ids if levels.get(kp_id) in ("unmastered", "fuzzy")),
        key=lambda kp_id: (LEVEL_PRIORITY[levels[kp_id]], kp_id),
    )
    # weak_order 的排序规则：
    # 1) LEVEL_PRIORITY 小的在前（未掌握0 → 模糊1）
    # 2) 同一档位按 kp_id 字典序排，保证每次结果一样
    for kp_id in weak_order:
        if sum(alloc.values()) >= count:
            break # 题量已经发完，不再给后面的薄弱点保底
        alloc[kp_id] += 1 # 每个薄弱点保底 1 题

    remaining = count - sum(alloc.values()) # 保底之后还剩多少题
    if remaining <= 0: # 没有剩余（例如 count 很小），直接返回已有保底结果
        return {kp_id: n for kp_id, n in alloc.items() if n > 0}

    weights = {
        # 没有给档位（缺省/未知）时按待评估权重 2 处理，避免“新知识点”永远分不到题
        kp_id: LEVEL_WEIGHTS.get(levels.get(kp_id, "insufficient"), 2)
        for kp_id in ids
    }
    total_weight = sum(weights.values()) # 所有权重之和
    # remaining（剩余题量），base[kp]：向下取整，
    raw = {kp_id: remaining * weights[kp_id] / total_weight for kp_id in ids}
    base = {kp_id: int(raw[kp_id]) for kp_id in ids}
    left = remaining - sum(base.values()) # 取整后剩余题数

    # 余数大的先拿；并列时权重大的优先；再并列按 ID 保证稳定（最大余数法）
    # 排序键前面的负号表示降序：余数大的在前、权重大的在前
    order = sorted(
        ids,
        key=lambda kp_id: (-(raw[kp_id] - base[kp_id]), -weights[kp_id], kp_id),
    )
    for kp_id in order[:left]:
        base[kp_id] += 1 # 只给前 left 个知识点各补 1 题

    for kp_id in ids:
        alloc[kp_id] += base[kp_id] # 把权重分配结果叠加到第一轮的保底上
    return {kp_id: n for kp_id, n in alloc.items() if n > 0} # 返回字典只保留 >0 的知识点


def weak_point_ids(
    kp_ids: Iterable[str],
    levels: Mapping[str, str] | None = None,
) -> list[str]:
    levels = levels or {}
    # 先筛出档位是“未掌握”或“模糊”的知识点
    weak = [kp_id for kp_id in kp_ids if levels.get(kp_id) in ("unmastered", "fuzzy")]
    # 先按档次优先级（未掌握在前、模糊在后），同档再按 kp_id 保证稳定
    return sorted(weak, key=lambda kp_id: (LEVEL_PRIORITY[levels[kp_id]], kp_id))

# 把掌握度档位转换成给模型的练习难度提示
def difficulty_hint(level: str) -> str:
    return LEVEL_DIFFICULTY_HINT.get(level, LEVEL_DIFFICULTY_HINT["insufficient"])
    # 未知档位用“待评估”的提示兜底，避免 KeyError 中断出题
