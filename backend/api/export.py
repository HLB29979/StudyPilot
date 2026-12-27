"""知识提纲导出服务 — MD / DOCX"""

from __future__ import annotations
import json
from io import BytesIO
from urllib.parse import quote
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .models import KnowledgePoint, Relation
from .llm_client import chat

router = APIRouter(prefix="/api", tags=["export"])

def _disp(name: str, ext: str) -> str:
    """生成 ASCII-safe 的 Content-Disposition 值"""
    return f"attachment; filename*=UTF-8''{quote(f'{name}-{ext}')}"

OUTLINE_SYSTEM_PROMPT = """你是一个教育知识整理专家。根据用户提供的知识点体系和原始资料，生成一份详细的、高质量的知识提纲。

要求：
1. 内容要丰富详实，不能只写标题，每个知识点要展开说明
2. 严格基于原始知识点内容，不要编造不存在的信息
3. 按合理的逻辑顺序组织（从基础到进阶）
4. 包含：概念定义、关键要点、易错点、记忆技巧（如有）
5. 使用markdown格式，层级清晰

请生成完整的知识提纲，用中文输出，markdown格式。"""


class ExportRequest(BaseModel):
    """导出请求"""
    subject: str
    knowledge_points: list[dict]
    relations: list[dict]
    format: str = "md"  # md 或 docx


class DocumentSnapshot(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=500000)


@router.post("/export/document")
def render_document(req: DocumentSnapshot):
    """排版客户端已预览的提纲、试卷或计划，不再调用模型。"""
    content = _md_to_docx(req.content, req.title)
    return StreamingResponse(
        BytesIO(content),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": _disp(req.title, "学舟.docx")},
    )


@router.post("/export/outline")
async def export_outline(req: ExportRequest):
    """生成知识提纲并导出为 MD 或 DOCX"""
    if not req.knowledge_points:
        raise HTTPException(status_code=400, detail="没有知识点可导出")

    # 组装原始数据给LLM
    kp_text = "\n".join(
        f"- {kp.get('title', '?')}：{kp.get('description', '')}（难度Lv{kp.get('difficulty', 1)}）"
        for kp in req.knowledge_points
    )
    rel_text = "\n".join(
        f"  {r.get('source', '?')} → {r.get('target', '?')}（{r.get('type', '')}）"
        for r in req.relations
    )

    # 取知识点标题作为"原始资料"的一部分传给LLM
    titles = [kp.get('title', '') for kp in req.knowledge_points]
    source_hint = "、".join(titles[:20])

    user_prompt = f"""## 科目
{req.subject}

## 知识点列表
{kp_text}

## 知识点关系
{rel_text}

## 覆盖的核心概念
{source_hint}

请基于以上知识点，生成一份详细的知识提纲（markdown格式）。
要求内容丰富，结构清晰，适合复习使用。每个知识点都要展开至少2-3个要点说明。"""

    try:
        md_content = await chat(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=OUTLINE_SYSTEM_PROMPT,
            temperature=0.3,
            max_tokens=8192,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI生成提纲失败: {str(e)}")

    # 清理 LLM 聊天前缀（如"好的，作为教育知识整理专家…"）
    import re
    md_content = re.sub(
        r'^(好的|没问题|当然|下面|以下是|这是|根据|我将|为您|我们来|开始|现在开始)[^。\n]*[。：:]\s*\n*',
        '', md_content, flags=re.MULTILINE
    )
    # 清理可能的 markdown 代码块包裹
    if md_content.startswith("```"):
        md_content = re.sub(r'^```(?:markdown)?\s*\n?', '', md_content)
        md_content = re.sub(r'\n?```\s*$', '', md_content)

    if req.format == "docx":
        # 生成 DOCX
        docx_bytes = _md_to_docx(md_content, req.subject)
        return StreamingResponse(
            BytesIO(docx_bytes),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": _disp(req.subject, "知识提纲.docx")},
        )
    else:
        # 返回 MD
        return StreamingResponse(
            iter([md_content.encode("utf-8")]),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": _disp(req.subject, "知识提纲.md")},
        )


@router.post("/export/outline/demo")
async def export_outline_demo():
    """演示 — 返回示例提纲"""
    demo_md = f"""# 数据结构 — 知识复习提纲

## 一、数据结构概述
**难度**：★☆☆☆☆ | **重要性**：基础入门

数据结构是计算机存储、组织数据的方式。合理选择数据结构可以显著提升算法效率。

> **记忆口诀**："线性表栈队，树图哈希堆"

### 关键要点
- 数据结构分为**线性结构**和**非线性结构**两大类
- 算法的效率通过**时间复杂度**和**空间复杂度**衡量
- 常见操作：增、删、改、查、遍历

---

## 二、线性表
**难度**：★★☆☆☆ | **重要性**：★★★★★

线性表是最基础的数据结构，元素之间呈线性排列关系，每个元素有唯一的前驱和后继（首尾除外）。

### 2.1 顺序表（数组实现）
- **特点**：内存连续，随机访问 O(1)
- **优点**：查找快、占用连续内存空间小
- **缺点**：插入/删除需要移动元素 O(n)

### 2.2 链表
- **特点**：节点分散存储，通过指针链接
- **优点**：插入/删除只需修改指针 O(1)
- **缺点**：不支持随机访问，查找 O(n)
- 常见变体：单链表、双链表、循环链表

> **易错点**：链表插入时要注意指针修改顺序，否则会丢失后续节点

---

## 三、栈（Stack）
**难度**：★★☆☆☆ | **重要性**：★★★★☆

栈是操作受限的线性表，只允许在一端（栈顶）进行插入和删除。

### 核心特性
- **LIFO**（后进先出）
- 基本操作：push（入栈）、pop（出栈）、peek（查看栈顶）

### 经典应用
- 函数调用栈
- 表达式求值（中缀转后缀）
- 括号匹配
- 浏览器的前进/后退

---

## 四、队列（Queue）
**难度**：★★☆☆☆ | **重要性**：★★★★☆

队列是先进先出（FIFO）的线性表，只允许在一端插入（队尾），另一端删除（队头）。

### 常见类型
| 类型 | 特点 | 应用场景 |
|------|------|---------|
| 普通队列 | 一端入一端出 | 排队系统 |
| 循环队列 | 复用数组空间 | 缓冲区 |
| 双端队列 | 两端都可操作 | 滑动窗口 |

### 对比栈与队列
| 特性 | 栈 | 队列 |
|------|-----|------|
| 顺序 | LIFO | FIFO |
| 入口/出口 | 同一端 | 两端 |
| 典型应用 | 递归、回溯 | BFS、缓存 |

---

## 五、树
**难度**：★★★☆☆ | **重要性**：★★★★★

树是层级关系的数据结构，由节点和边组成。每个节点有零个或多个子节点。

### 5.1 二叉树
每个节点最多有两个子节点（左子、右子）。

**遍历方式**（重点！）：
| 遍历方式 | 顺序 | 口诀 |
|---------|------|------|
| 前序遍历 | 根→左→右 | "根左右" |
| 中序遍历 | 左→根→右 | "左根右" |
| 后序遍历 | 左→右→根 | "左右根" |
| 层序遍历 | 逐层从左到右 | BFS |

> **面试高频题**：已知前序+中序，重建二叉树

### 5.2 二叉搜索树（BST）
- **性质**：左子树所有节点 < 根节点 < 右子树所有节点
- **查找**：平均 O(log n)，最坏 O(n)
- **易错点**：删除节点时要分三种情况讨论

---

## 六、图
**难度**：★★★★☆ | **重要性**：★★★★☆

由顶点（Vertex）和边（Edge）组成，可表示复杂关系。

### 分类
- **有向图 vs 无向图**
- **带权图 vs 无权图**
- 连通图、强连通图、完全图

### 遍历算法
| 算法 | 数据结构 | 应用 |
|------|---------|------|
| DFS（深度优先） | 栈/递归 | 连通性检测 |
| BFS（广度优先） | 队列 | 最短路径 |

### 经典算法
- **最小生成树**：Prim / Kruskal
- **最短路径**：Dijkstra（单源）、Floyd（多源）
- **拓扑排序**：有向无环图

---

## 七、排序算法
**难度**：★★★☆☆ | **重要性**：★★★★★

### 常见排序对比
| 算法 | 平均时间 | 最坏时间 | 空间 | 稳定 |
|------|---------|---------|------|------|
| 冒泡排序 | O(n²) | O(n²) | O(1) | ✅ |
| 选择排序 | O(n²) | O(n²) | O(1) | ❌ |
| 插入排序 | O(n²) | O(n²) | O(1) | ✅ |
| 快速排序 | O(n log n) | O(n²) | O(log n) | ❌ |
| 归并排序 | O(n log n) | O(n log n) | O(n) | ✅ |
| 堆排序 | O(n log n) | O(n log n) | O(1) | ❌ |

> **记忆技巧**："快选希堆不稳定"——快速、选择、希尔、堆排序是不稳定排序

### 快速排序要点
1. 选定 pivot（基准值）
2. 分区：小于 pivot 的放左边，大于的放右边
3. 递归对左右分区排序
4. **最坏情况**：数组已经有序，pivot 选第一个/最后一个 → O(n²)
5. **优化**：随机选取 pivot / 三数取中法

---

*提纲由 StudyPilot 自动生成 · 基于用户提供的知识点体系*"""
    return StreamingResponse(
        iter([demo_md.encode("utf-8")]),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": _disp("数据结构", "知识提纲.md")},
    )


def _parse_inline(text: str):
    """解析行内加粗 **text**，返回 (segments, is_bold) 列表"""
    import re
    parts = re.split(r'(\*\*.*?\*\*)', text)
    result = []
    for p in parts:
        if p.startswith('**') and p.endswith('**'):
            result.append((p[2:-2], True))
        elif p:
            result.append((p, False))
    return result


def _md_to_docx(md_text: str, title: str) -> bytes:
    """将 Markdown 转换为原生 Word DOCX 格式"""
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches, Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    import re

    def _set_ea_font(obj, font_name='等线'):
        """安全设置东亚字体（支持 run 和 Style 对象）"""
        if not hasattr(obj, 'element'):
            return
        elem = obj.element
        rPr = elem.find(qn('w:rPr'))
        if rPr is None:
            rPr = OxmlElement('w:rPr')
            elem.append(rPr)
        rFonts = rPr.find(qn('w:rFonts'))
        if rFonts is None:
            rFonts = OxmlElement('w:rFonts')
            rPr.append(rFonts)
        rFonts.set(qn('w:eastAsia'), font_name)

    doc = Document()

    # 页面设置 A4

    # Normal 样式
    style = doc.styles['Normal']
    style.font.name = '等线'
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.5
    style.paragraph_format.space_after = Pt(4)
    _set_ea_font(style)

    # 标题样式调整
    for lv in range(1, 4):
        hs = doc.styles[f'Heading {lv}']
        hs.font.color.rgb = RGBColor(0x1B, 0x48, 0x7C)
        _set_ea_font(hs)

    def _add_run(para, text, bold=False, italic=False, color=None, size=None):
        run = para.add_run(text)
        run.bold = bold
        run.italic = italic
        if color:
            run.font.color.rgb = color
        if size:
            run.font.size = Pt(size)
        return run

    def _add_rich_para(text, bold_all=False, style_name=None, indent_left=None):
        """添加段落，支持 **加粗** 语法"""
        p = doc.add_paragraph(style=style_name) if style_name else doc.add_paragraph()
        if indent_left:
            p.paragraph_format.left_indent = Inches(indent_left)
        p.paragraph_format.space_after = Pt(3)
        # 解析行内加粗
        segments = _parse_inline(text)
        for seg_text, is_bold in segments:
            _add_run(p, seg_text, bold=bold_all or is_bold)
        return p

    # ===== 文档标题 =====
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_after = Pt(16)
    run = title_p.add_run(title)
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(0x1B, 0x48, 0x7C)
    _set_ea_font(run)

    # 副标题线
    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.paragraph_format.space_after = Pt(20)
    _add_run(sub_p, '— StudyPilot 智能学习伴侣生成 —', size=10, color=RGBColor(0x99, 0x99, 0x99), italic=True)

    # ===== 逐行转换 =====
    lines = md_text.split('\n')
    i = 0
    table_rows_buffer = []  # 缓存表格行

    def _flush_table():
        """把缓存的表格行渲染为 Word 表格"""
        nonlocal table_rows_buffer
        if not table_rows_buffer or len(table_rows_buffer) < 2:
            table_rows_buffer = []
            return
        # 第一行是表头，第二行是分隔行
        header_cells = [c.strip() for c in table_rows_buffer[0].split('|') if c.strip()]
        col_count = len(header_cells)
        if col_count == 0:
            table_rows_buffer = []
            return

        data_rows = []
        for row_text in table_rows_buffer[2:]:
            cells = [c.strip() for c in row_text.split('|') if c.strip()]
            if cells:
                data_rows.append(cells)

        if not data_rows:
            table_rows_buffer = []
            return

        table = doc.add_table(rows=1 + len(data_rows), cols=col_count)
        table.style = 'Table Grid'
        table.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # 设置列宽
        col_width = int(14 / col_count * 2.54 / 0.035)  # emu
        for row in table.rows:
            for idx, cell in enumerate(row.cells):
                cell.width = Cm(14 / col_count)

        # 表头
        for idx, h in enumerate(header_cells):
            cell = table.rows[0].cells[idx]
            cell.text = ''
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(h)
            run.bold = True
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            # 深蓝色背景
            from docx.oxml import OxmlElement
            shading = OxmlElement('w:shd')
            shading.set(qn('w:fill'), '1B487C')
            cell._tc.get_or_add_tcPr().append(shading)

        # 数据行
        for ri, row_cells in enumerate(data_rows):
            for ci, val in enumerate(row_cells):
                if ci < col_count:
                    cell = table.rows[ri + 1].cells[ci]
                    cell.text = ''
                    p = cell.paragraphs[0]
                    # 解析行内加粗
                    segments = _parse_inline(val)
                    for seg_text, is_bold in segments:
                        run = p.add_run(seg_text)
                        run.font.size = Pt(10)
                        run.bold = is_bold
                    # 交替行底色
                    if ri % 2 == 1:
                        from docx.oxml import OxmlElement
                        shading = OxmlElement('w:shd')
                        shading.set(qn('w:fill'), 'EAF2F8')
                        cell._tc.get_or_add_tcPr().append(shading)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        table_rows_buffer = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        i += 1

        if not stripped:
            _flush_table()
            continue

        # 标题
        if stripped.startswith('### '):
            _flush_table()
            doc.add_heading(stripped[4:], level=3)
        elif stripped.startswith('## '):
            _flush_table()
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith('# '):
            _flush_table()
            doc.add_heading(stripped[2:], level=1)

        # 表格行
        elif stripped.startswith('|') and '|' in stripped[1:]:
            # 忽略分隔行（|---|----|）
            if re.match(r'^\|[\s\-:]+\|', stripped):
                continue
            table_rows_buffer.append(stripped)

        # 引用
        elif stripped.startswith('> '):
            _flush_table()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.3)
            p.paragraph_format.space_after = Pt(3)
            quote_text = stripped[2:]
            segments = _parse_inline(quote_text)
            for seg_text, is_bold in segments:
                run = p.add_run(seg_text)
                run.italic = True
                run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
                run.bold = is_bold

        # 无序列表
        elif stripped.startswith('- ') or stripped.startswith('* '):
            _flush_table()
            _add_rich_para(stripped[2:], style_name='List Bullet')

        # 有序列表（1. xxx）
        elif re.match(r'^\d+[\.\、]\s', stripped):
            _flush_table()
            # 去掉序号，用 Word 自动编号代替
            text_content = re.sub(r'^\d+[\.\、]\s*', '', stripped)
            _add_rich_para(text_content, style_name='List Number')

        # 分隔线
        elif stripped.startswith('---') and len(stripped) >= 3:
            _flush_table()
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            # 加一条底线
            pBdr = doc.styles['Normal'].element
            from docx.oxml import OxmlElement
            pPr = p._p.get_or_add_pPr()
            pBdr = OxmlElement('w:pBdr')
            bottom = OxmlElement('w:bottom')
            bottom.set(qn('w:val'), 'single')
            bottom.set(qn('w:sz'), '6')
            bottom.set(qn('w:space'), '4')
            bottom.set(qn('w:color'), 'CCCCCC')
            pBdr.append(bottom)
            pPr.append(pBdr)

        # 普通段落（处理 **加粗**）
        else:
            _flush_table()
            _add_rich_para(stripped)

    _flush_table()

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()
