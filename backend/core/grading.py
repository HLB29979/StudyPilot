"""作答判定。

计划书要求「客观题自动判分，主观题先由学生对照答案确认」。
- choice / fill：服务端按参考答案自动判分；
- short / essay：必须由客户端提交 self_result（correct / incorrect）。

选择题既接受选项字母（B），也接受选项原文（栈），还会把
「B. 栈」这种混合写法归一成字母后比较。
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

AUTO_TYPES = {"choice", "fill"}
SELF_TYPES = {"short", "essay"}

_OPTION_LETTER_RE = re.compile(r"^\s*([A-Za-z])(?:\s*[.、．)）:：].*)?\s*$")
_OPTION_PREFIX_RE = re.compile(r"^\s*([A-Za-z])\s*[.、．)）:：]\s*(.*)$")


def normalize_text(value: str | None) -> str:
    """全角转半角、去空白、去常见标点后比较。"""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).strip().lower()
    text = re.sub(r"\s+", "", text)
    return re.sub(r"[，,。；;：:、\"'“”‘’（）()\[\]【】《》<>!?！？…·\-—_/\\^]", "", text)


def _option_letter(value: str, options: Iterable[str] | None) -> str | None:
    if not value:
        return None
    match = _OPTION_LETTER_RE.match(value)
    if match:
        return match.group(1).upper()

    target = normalize_text(value)
    if not target:
        return None
    for option in options or []:
        prefix = _OPTION_PREFIX_RE.match(option)
        if prefix and normalize_text(prefix.group(2)) == target:
            return prefix.group(1).upper()
    return None


def _grade_choice(answer: str, response: str, options: list[str] | None) -> bool:
    answer_letter = _option_letter(answer, options)
    response_letter = _option_letter(response, options)
    if answer_letter and response_letter:
        return answer_letter == response_letter
    return normalize_text(answer) == normalize_text(response)


def _grade_fill(answer: str, response: str) -> bool:
    # 参考答案可能写成「栈 / 堆栈」「O(n²) 或 O(n^2)」
    alternatives = re.split(r"[/／|｜]|或", answer)
    target = normalize_text(response)
    if not target:
        return False
    return any(normalize_text(item) == target for item in alternatives if normalize_text(item))


def grade_answer(
    question: dict,
    response: str = "",
    self_result: str | None = None,
) -> tuple[str, str]:
    """返回 ``(result, method)``。

    result 为 ``correct`` / ``incorrect``；method 为 ``auto`` / ``self``。
    主观题缺少 self_result 时抛 ``ValueError``，由 API 转成 400。
    """
    qtype = (question.get("type") or "").strip()
    answer = question.get("answer") or ""

    if qtype == "choice":
        options = question.get("options") or []
        return (
            "correct" if _grade_choice(answer, response, options) else "incorrect",
            "auto",
        )
    if qtype == "fill":
        return ("correct" if _grade_fill(answer, response) else "incorrect", "auto")
    if qtype in SELF_TYPES:
        if self_result not in ("correct", "incorrect"):
            raise ValueError("主观题需要学生对照参考答案后提交 self_result")
        return self_result, "self"
    raise ValueError(f"不支持的题型: {qtype or '(空)'}")
