"""按来源分段的文本切块。

旧实现只取正文前 3000 字，长课件后面的考点会直接丢失。这里按
「页 / 段」把文本分组，每组不超过 max_chars 再交给模型；每个分组
保留来源段落 ID，提取结果就能写回具体页码或段落。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DEFAULT_MAX_CHARS = 3000


@dataclass
class TextChunk:
    text: str
    segments: list[dict] = field(default_factory=list)   # 来源段落（含 id/location_label）
    labels: list[str] = field(default_factory=list)      # 去重后的位置标签

    def labeled_text(self) -> str:
        """标签只用于模型输入，保留原文、分段 ID 与字数。"""
        return "\n\n".join(
            f"【来源：{seg['location_label']}】\n{seg['text']}"
            if seg.get("location_label") else seg["text"]
            for seg in self.segments
        )


def _split_long_text(text: str, limit: int) -> list[str]:
    """单段超长时先按空行，再按长度硬切。"""
    pieces: list[str] = []
    current = ""
    for para in re.split(r"\n{2,}", text):
        para = para.strip()
        if not para:
            continue
        while len(para) > limit:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(para[:limit])
            para = para[limit:]
        if current and len(current) + len(para) + 2 > limit:
            pieces.append(current)
            current = ""
        current = f"{current}\n\n{para}".strip() if current else para
    if current:
        pieces.append(current)
    return [p for p in pieces if p.strip()]


def chunk_segments(
    segments: list[dict],
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[TextChunk]:
    """把来源段落按顺序拼成不超过 ``max_chars`` 的块。

    ``segments`` 中每项至少要有 ``id``、``location_label``、``text``。
    超长段落会被切成多块，但都指向同一个来源段落 ID。
    """
    chunks: list[TextChunk] = []
    current: list[dict] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if not current:
            return
        labels: list[str] = []
        for seg in current:
            label = seg.get("location_label") or ""
            if label and label not in labels:
                labels.append(label)
        chunks.append(
            TextChunk(
                text="\n\n".join(seg["text"] for seg in current),
                segments=list(current),
                labels=labels,
            )
        )
        current = []
        current_len = 0

    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        label = seg.get("location_label") or ""
        if len(text) > max_chars:
            flush()
            for piece in _split_long_text(text, max_chars):
                chunks.append(
                    TextChunk(
                        text=piece,
                        segments=[{**seg, "text": piece}],
                        labels=[label] if label else [],
                    )
                )
            continue
        if current and current_len + len(text) > max_chars:
            flush()
        current.append({**seg, "text": text})
        current_len += len(text) + 2

    flush()
    return chunks


def chunk_plain_text(text: str, max_chars: int = DEFAULT_MAX_CHARS) -> list[TextChunk]:
    """无来源信息时的兜底：整段文本按段落切块。"""
    if not text.strip():
        return []
    pseudo = {"id": None, "location_label": "全文", "text": text}
    return chunk_segments([pseudo], max_chars=max_chars)
