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
    value = unicodedata.normalize("NFKC", value).strip()
    choices = list(options or [])
    match = _OPTION_LETTER_RE.match(value)
    if match:
        letter = match.group(1).upper()
        if not choices or ord(letter) - 65 < len(choices):
            return letter

    target = normalize_text(value)
    if not target:
        return None
    matches = []
    for i, option in enumerate(choices):
        prefix = _OPTION_PREFIX_RE.match(option)
        text = prefix.group(2) if prefix else option
        if normalize_text(text) == target:
            matches.append(chr(65 + i))
    return matches[0] if len(matches) == 1 else None


def choice_key(answer: str, options: list[str] | None) -> str | None:
    """只向单选练习提供能对应到一个有效选项的答案。"""
    if not options or not 2 <= len(options) <= 6:
        return None
    seen = set()
    for i, option in enumerate(options):
        option = unicodedata.normalize("NFKC", option)
        prefix = _OPTION_PREFIX_RE.match(option)
        if prefix and prefix.group(1).upper() != chr(65 + i):
            return None
        body = " ".join((prefix.group(2) if prefix else option).split())
        if not body or body in seen:
            return None
        seen.add(body)
    return _option_letter(answer, options)


def fifo_matches(stem: str, options: list[str]) -> list[str] | None:
    """对普通队列的完整排列题枚举所有符合题意的选项，其他题型交给独立复核。"""
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", stem))
    if re.search(r"双端|优先|栈|多个队列|两个队列|队首插入|队尾删除", text):
        return None
    match = re.search(r"([A-Za-z0-9](?:[、,][A-Za-z0-9])+)(?:依次|顺序)入队", text)
    if not match or not re.search(r"出队(?:序列|顺序|次序)", text):
        return None
    order = re.sub("[、,]", "", match[1])
    sequences = []
    for i, option in enumerate(options):
        value = unicodedata.normalize("NFKC", option)
        # A、B、C 也可能是序列本身，先尝试完整内容再尝试去掉选项前缀。
        body = re.sub(r"[\s、,→]", "", value)
        if sorted(body) != sorted(order):
            prefix = _OPTION_PREFIX_RE.match(value)
            if not prefix or prefix[1].upper() != chr(65 + i):
                return None
            body = re.sub(r"[\s、,→]", "", prefix[2])
            if sorted(body) != sorted(order):
                return None
        sequences.append(body)
    negative = bool(re.search(r"不可能|不能|不正确|错误|不合法|无法|不符合", text))
    return [chr(65 + i) for i, seq in enumerate(sequences) if (seq == order) != negative]


_CONCLUSION = re.compile(
    r"(?:答案\s*(?:应(?:该)?[为是]|为|是|选|:)|故选|应选|所以选|(?:^|[。;!])\s*选)"
    r"\s*:?\s*([A-F])(?=\s*(?:[。.;!]|$))"
    r"|选项\s*([A-F])\s*(?:是)?正确(?=\s*(?:[。.;!]|$))", re.I
)


def checked_choice_key(answer: str, options: list[str] | None, explanation: str | None,
                       *, stem: str = "", require_conclusion: bool = False) -> str | None:
    """拒绝自相矛盾的单选题，不根据解析擅自改写答案。"""
    key = choice_key(answer, options)
    if not key:
        return None
    matches = fifo_matches(stem, options or [])
    if matches is not None and matches != [key]:
        return None
    text = unicodedata.normalize("NFKC", explanation or "").replace("*", "")
    conclusions = {(a or b).upper() for a, b in _CONCLUSION.findall(text)}
    if conclusions or require_conclusion:
        return key if conclusions == {key} else None
    return key


def _grade_choice(answer: str, response: str, options: list[str] | None) -> bool:
    if not response.strip():
        return False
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
