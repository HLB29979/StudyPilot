"""知识点掌握度计算。

规则来自课设计划书《学舟 StudyPilot 软件开发计划书》：

- 有效作答少于 2 次               → 待评估（insufficient）
- 最近连续 2 次正确               → 掌握（mastered）
- 先错后对，但还没连续对两次       → 模糊（fuzzy）
- 最近一次仍错，且同类题累计错 ≥2 → 未掌握（unmastered）

人工修正不覆盖原始作答，而是单独存一行 mastery_overrides；对外展示时
人工修正优先，重置只需删除那一行，自动结果立即恢复。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

VALID_LEVELS = ("insufficient", "unmastered", "fuzzy", "mastered")

LEVEL_LABELS = {
    "insufficient": "待评估",
    "unmastered": "未掌握",
    "fuzzy": "模糊",
    "mastered": "掌握",
}

# 薄弱点排序：未掌握比模糊更优先
LEVEL_PRIORITY = {"unmastered": 0, "fuzzy": 1, "insufficient": 2, "mastered": 3}


@dataclass(frozen=True)
class AnswerRecord:
    """计算掌握度所需的最小作答事实。"""

    result: str          # correct / incorrect
    answered_at: str     # UTC ISO 8601


@dataclass(frozen=True)
class MasteryState:
    level: str # 机器档位：insufficient / unmastered / fuzzy / mastered
    label: str # 中文展示：待评估 / 未掌握 / 模糊 / 掌握
    rule: str  # 给用户看的判断依据，如“最近连续 2 次答对”
    answer_count: int   # 有效作答总次数
    correct_count: int  # 累计答对次数
    error_count: int    # 累计答错次数
    consecutive_correct: int      # 末尾连续答对的次数
    last_answered_at: str | None  # 最近一次作答时间；无作答时是 None


def compute_mastery(records: Sequence[AnswerRecord]) -> MasteryState:
    """按时间顺序计算单个知识点的掌握度。

    调用方应传入按作答时间升序排列的记录；这里再做一次稳定排序，
    保证离线同步补传的乱序事件也能得到一致结果。
    """
    # 先按作答时间升序排序，后面的“最近一次”和“连续答对”才有意义
    ordered = sorted(records, key=lambda r: r.answered_at)
    # 逐条校验结果枚举，防止脏数据让后面的逻辑误判
    for record in ordered:
        if record.result not in ("correct", "incorrect"):
            raise ValueError(f"无效的作答结果: {record.result!r}")

    # ① 统计同一个知识点的有效作答。两次作答可以来自不同题目，也可以来自不同练习场次。
    answer_count = len(ordered) # 总有效作答数
    correct_count = sum(1 for r in ordered if r.result == "correct") # 统计答对
    error_count = answer_count - correct_count # 错误数 = 总数 - 正确数

    # ② 从最新一次向前数，遇到第一条错误就停止。这样得到的是当前连续答对次数。
    # 例如按时间先后“对、对、错”和“错、对、对”都是三题对两题，但后者最近连续答对了两次。
    consecutive_correct = 0 # 从最新一次往前倒退，累计末尾连续答对次数
    for record in reversed(ordered):
        if record.result != "correct":
            break
        consecutive_correct += 1

    # ③ 先看作答次数是否足够，再看最近的表现。只答错一次时，系统会等待更多证据。
    # 例如同一知识点依次答“错、错、对、对”，自动等级依次为“待评估、未掌握、模糊、掌握”。
    if answer_count < 2:
        # 规则 1：有效作答少于 2 次，样本不足 → 待评估
        level = "insufficient"
        rule = f"再完成 {2 - answer_count} 次该知识点的有效作答，即可自动评估掌握度。"
    elif consecutive_correct >= 2: 
        # 规则 2：最近连续答对至少 2 次 → 掌握
        level = "mastered"
        rule = "最近连续 2 次答对"
    # “未掌握”要求最近一次答错，并且累计至少错两次。这两次错误不必连续。
    elif ordered[-1].result == "incorrect" and error_count >= 2:
        # 规则 3：最近一次仍错，且累计错至少 2 次 → 未掌握
        level = "unmastered"
        rule = "同类题再次答错"
    elif ordered[-1].result == "correct":
        # 规则 4a：最近答对，但还没达到末尾连续两次答对 → 模糊
        level = "fuzzy"
        rule = "先错后对，尚未连续答对两次"
    else:
        # 规则 4b：最近答错，但累计错误数不到 2 → 模糊
        level = "fuzzy"
        rule = "最近一次答错，尚未重复出错"

    # ④ 把等级和判断依据一起返回。客户端可以展示规则、作答次数和错误次数，方便用户核对。
    return MasteryState(
        level=level,                  # 英文档位
        label=LEVEL_LABELS[level],    # 中文显示名
        rule=rule,                    # 本次判断依据
        answer_count=answer_count,    # 作答次数证据
        correct_count=correct_count,  
        error_count=error_count,
        consecutive_correct=consecutive_correct, # 末尾连续答对的次数
        last_answered_at=ordered[-1].answered_at if ordered else None,
        # 最近一次作答时间：无作答时是 None，避免 ordered[-1] 越界
    )


def is_weak(level: str) -> bool:
    """需要优先安排练习/复习的档位。"""
    return level in ("unmastered", "fuzzy")# 只有“未掌握”和“模糊”算薄弱点
