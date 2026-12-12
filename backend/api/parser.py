"""多格式文件解析器 — 按页/段返回带来源位置的文字。

保留 ``extract_text`` 兼容旧调用；新增 ``extract_segments`` 供课程
入库使用：每段带 ``location_label``（第3页 / 第12段 / 表格1），
后续知识点就能记录「来自哪份文件的哪一页」。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SUPPORTED_EXTENSIONS = {".pptx", ".ppt", ".docx", ".doc", ".pdf", ".md", ".txt"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


@dataclass(frozen=True)
class ExtractedSegment:
    location_label: str
    text: str
    page_no: int | None = None
    para_no: int | None = None


def detect_file_type(filename: str) -> str:
    """根据文件名后缀判断文件类型"""
    ext = Path(filename).suffix.lower()
    mapping = {
        ".pptx": "pptx",
        ".ppt": "ppt",
        ".docx": "docx",
        ".doc": "doc",
        ".pdf": "pdf",
        ".md": "markdown",
        ".txt": "text",
    }
    return mapping.get(ext, "unknown")


def extract_text(content: bytes, filename: str) -> str:
    """自动检测文件类型并提取文字（兼容旧接口）。"""
    return "\n\n".join(seg.text for seg in extract_segments(content, filename))


def extract_segments(content: bytes, filename: str) -> list[ExtractedSegment]:
    """解析文件，返回带来源位置的段落列表。"""
    ftype = detect_file_type(filename)

    if ftype == "pptx":
        return _segments_pptx(content)
    if ftype == "ppt":
        return _segments_ppt()
    if ftype == "docx":
        return _segments_docx(content)
    if ftype == "doc":
        return _segments_doc(content)
    if ftype == "pdf":
        return _segments_pdf(content)
    if ftype == "markdown":
        return _segments_markdown(content.decode("utf-8", errors="replace"))
    if ftype == "text":
        return _segments_plain(content.decode("utf-8", errors="replace"))
    raise ValueError(
        f"不支持的文件格式: {Path(filename).suffix}，请上传 PPTX / DOCX / PDF / MD / TXT"
    )


def _segments_pptx(content: bytes) -> list[ExtractedSegment]:
    from io import BytesIO

    from pptx import Presentation

    prs = Presentation(BytesIO(content))
    segments: list[ExtractedSegment] = []

    for i, slide in enumerate(prs.slides, 1):
        lines = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        lines.append(text)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
        if lines:
            segments.append(
                ExtractedSegment(location_label=f"第{i}页", text="\n".join(lines), page_no=i)
            )

    return segments


def _segments_ppt() -> list[ExtractedSegment]:
    raise ValueError("检测到旧版 .ppt 格式，请在 PowerPoint 中另存为 .pptx 后重试")


def _segments_docx(content: bytes) -> list[ExtractedSegment]:
    from io import BytesIO

    from docx import Document

    doc = Document(BytesIO(content))
    segments: list[ExtractedSegment] = []
    para_no = 0

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        para_no += 1
        segments.append(
            ExtractedSegment(location_label=f"第{para_no}段", text=text, para_no=para_no)
        )

    for table_index, table in enumerate(doc.tables, 1):
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            segments.append(
                ExtractedSegment(location_label=f"表格{table_index}", text="\n".join(rows))
            )

    return segments


def _segments_doc(content: bytes) -> list[ExtractedSegment]:
    """旧版 .doc — 尝试用文本模式读取。"""
    try:
        text = content.decode("utf-8", errors="replace")
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        if len(text.strip()) > 50:
            return _segments_plain(text)
    except Exception:
        pass
    raise ValueError(
        "检测到旧版 .doc 格式，请在 Word 中另存为 .docx 后重试\n"
        "（提示：用 WPS / Word 打开 -> 另存为 -> 选择 .docx 格式）"
    )


def _segments_pdf(content: bytes) -> list[ExtractedSegment]:
    import fitz  # PyMuPDF

    doc = fitz.open(stream=content, filetype="pdf")
    segments: list[ExtractedSegment] = []
    for i, page in enumerate(doc, 1):
        text = page.get_text().strip()
        if text:
            segments.append(ExtractedSegment(location_label=f"第{i}页", text=text, page_no=i))
    doc.close()
    return segments


def _segments_markdown(text: str) -> list[ExtractedSegment]:
    """按标题切章节；没有标题时退化为按空行分段落。"""
    if not re.search(r"^\s{0,3}#{1,6}\s+", text, re.MULTILINE):
        return _segments_plain(text)

    segments: list[ExtractedSegment] = []
    current: list[str] = []
    label = "前言"

    def flush() -> None:
        body = "\n".join(current).strip()
        if body:
            segments.append(ExtractedSegment(location_label=label, text=body))

    for line in text.splitlines():
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.*)$", line)
        if heading:
            flush()
            label = heading.group(1).strip() or "未命名章节"
            current = [line]
        else:
            current.append(line)
    flush()
    return segments


def _segments_plain(text: str) -> list[ExtractedSegment]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    return [
        ExtractedSegment(location_label=f"第{i}段", text=block, para_no=i)
        for i, block in enumerate(blocks, 1)
    ]
