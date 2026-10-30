"""多格式文件解析器 — 自动识别类型并提取文字"""

from __future__ import annotations
import re
from pathlib import Path


def detect_file_type(filename: str) -> str:
    """根据文件名后缀判断文件类型"""
    ext = Path(filename).suffix.lower()
    mapping = {
        ".pptx": "pptx",
        ".ppt":  "ppt",
        ".docx": "docx",
        ".doc":  "doc",
        ".pdf":  "pdf",
        ".md":   "markdown",
        ".txt":  "text",
    }
    return mapping.get(ext, "unknown")


def extract_text(content: bytes, filename: str) -> str:
    """自动检测文件类型并提取文字"""
    ftype = detect_file_type(filename)

    if ftype == "pptx":
        return _extract_pptx(content)
    elif ftype == "ppt":
        return _extract_ppt(content)
    elif ftype == "docx":
        return _extract_docx(content)
    elif ftype == "doc":
        return _extract_doc(content)
    elif ftype == "pdf":
        return _extract_pdf(content)
    elif ftype in ("markdown", "text"):
        return content.decode("utf-8", errors="replace")
    else:
        raise ValueError(f"不支持的文件格式: {Path(filename).suffix}，请上传 PPTX / DOCX / PDF / MD / TXT")


def _extract_pptx(content: bytes) -> str:
    """从 .pptx 提取文字"""
    from pptx import Presentation
    from io import BytesIO

    prs = Presentation(BytesIO(content))
    slides_text = []

    for i, slide in enumerate(prs.slides, 1):
        lines = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        lines.append(text)
            if shape.has_table:
                table = shape.table
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
        if lines:
            slides_text.append(f"--- 第{i}页 ---\n" + "\n".join(lines))

    return "\n\n".join(slides_text)


def _extract_ppt(content: bytes) -> str:
    """旧版 .ppt — 提示转格式"""
    raise ValueError("检测到旧版 .ppt 格式，请在 PowerPoint 中另存为 .pptx 后重试")


def _extract_docx(content: bytes) -> str:
    """从 .docx 提取文字"""
    from docx import Document
    from io import BytesIO

    doc = Document(BytesIO(content))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    # 也提取表格内容
    tables_text = []
    for table in doc.tables:
        rows_text = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                rows_text.append(" | ".join(cells))
        if rows_text:
            tables_text.append("--- 表格 ---\n" + "\n".join(rows_text))

    text = "\n".join(paragraphs)
    if tables_text:
        text += "\n\n" + "\n\n".join(tables_text)

    return text


def _extract_doc(content: bytes) -> str:
    """旧版 .doc — 尝试用文本模式读取"""
    # 一些 .doc 文件可以用文本模式读到内容
    try:
        text = content.decode("utf-8", errors="replace")
        # 过滤掉不可读字符
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', text)
        if len(text.strip()) > 50:  # 有实质内容
            return text
    except Exception:
        pass
    raise ValueError(
        "检测到旧版 .doc 格式，请在 Word 中另存为 .docx 后重试\n"
        "（提示：用 WPS / Word 打开 -> 另存为 -> 选择 .docx 格式）"
    )


def _extract_pdf(content: bytes) -> str:
    """从 PDF 提取文字"""
    import fitz  # PyMuPDF

    doc = fitz.open(stream=content, filetype="pdf")
    pages_text = []

    for i, page in enumerate(doc, 1):
        text = page.get_text().strip()
        if text:
            pages_text.append(f"--- 第{i}页 ---\n{text}")

    doc.close()
    return "\n\n".join(pages_text)
