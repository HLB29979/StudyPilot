"""复习计划生成 API — 根据知识点+考试日期规划每日任务"""

from __future__ import annotations
import json
import re
from io import BytesIO
from datetime import datetime, date
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .models import StudyPlanRequest, StudyPlanResponse, PlanDay
from .llm_client import chat

router = APIRouter(tags=["studyplan"])

STUDYPLAN_SYSTEM_PROMPT = """你是一个学习规划专家。根据用户提供的知识点体系和考试日期，制定一份科学、可执行的每日复习计划。

规划原则：
1. 按"由基础到进阶"的顺序安排复习
2. 考虑知识点之间的先修依赖关系
3. 每天安排 2-4 个知识点，难度搭配合理
4. 如果提供了练习题，将对应知识点的题目分配到当天
5. 考前 1-2 天安排总复习/查漏补缺
6. 每项标注建议用时，每天总复习时间控制在合理范围

请按以下 JSON 格式返回（纯 JSON，不要 markdown 包裹）：

{
  "plan_days": [
    {
      "day": 1,
      "date": "7月21日",
      "title": "基础概念梳理",
      "knowledge_points": ["线性表", "栈"],
      "exercises": ["选择题1", "填空题2"],
      "duration": "1.5小时"
    }
  ],
  "summary": "整体复习建议文字"
}"""


@router.post("/generate", response_model=StudyPlanResponse)
async def generate_plan(req: StudyPlanRequest):
    """根据知识点和考试日期生成复习计划"""
    if not req.knowledge_points:
        raise HTTPException(status_code=400, detail="没有知识点，无法生成计划")
    if not req.exam_date:
        raise HTTPException(status_code=400, detail="请填写考试日期")

    # 解析考试日期算天数
    try:
        exam_dt = datetime.strptime(req.exam_date, "%Y-%m-%d").date()
        today = date.today()
        total_days = (exam_dt - today).days
        if total_days < 1:
            raise HTTPException(status_code=400, detail="考试日期必须在今天之后")
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式错误，请用 YYYY-MM-DD 格式")

    # 组装知识点列表
    kp_lines = []
    for kp in req.knowledge_points:
        diff_star = "★" * kp.get("difficulty", 1) + "☆" * (5 - kp.get("difficulty", 1))
        kp_lines.append(f"- {kp.get('title', '?')}：{kp.get('description', '')}（难度{diff_star}）")

    rel_lines = []
    for r in req.relations:
        rel_lines.append(f"  {r.get('source', '?')} → {r.get('target', '?')}（{r.get('type', '')}）")

    # 如果有练习题
    ex_lines = []
    if req.exercises:
        for i, ex in enumerate(req.exercises, 1):
            ex_lines.append(f"  {i}. [{ex.get('type','?')}] {ex.get('question','')[:60]}")
        ex_note = "\n## 配套练习题\n" + "\n".join(ex_lines)
    else:
        ex_note = ""

    depth_names = {"light": "轻松", "normal": "标准", "intensive": "强化"}
    depth_desc = {
        "light": "每天复习 2 个知识点，用时控制在 1 小时内，适合考前浏览",
        "normal": "每天复习 2-3 个知识点，用时 1-2 小时，适合系统复习",
        "intensive": "每天复习 3-4 个知识点，用时 2-3 小时，适合深度备考",
    }

    user_prompt = f"""## 科目
{req.subject}

## 考试日期
{req.exam_date}（距离今天还有 {total_days} 天）

## 复习天数
共 {total_days} 天

## 知识点列表
{chr(10).join(kp_lines)}

## 知识点关系
{chr(10).join(rel_lines)}
{ex_note}

## 规划要求
- 复习模式：{depth_names.get(req.depth, '标准')}
- {depth_desc.get(req.depth, depth_desc['normal'])}
- 如果提供了练习题，请分配到对应的复习日中
- 注意知识点的先后顺序，有前置依赖的放前面
- 最后 1-2 天安排综合回顾

请制定详细的每日复习计划。"""

    try:
        raw = await chat(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=STUDYPLAN_SYSTEM_PROMPT,
            temperature=0.3,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI 生成计划失败: {str(e)}")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', raw, re.DOTALL)
        if m:
            data = json.loads(m.group(1))
        else:
            raise HTTPException(status_code=502, detail=f"AI 返回格式异常: {raw[:200]}")

    plan_days = [PlanDay(**pd) for pd in data.get("plan_days", [])]
    summary = data.get("summary", "")

    return StudyPlanResponse(
        subject=req.subject,
        exam_date=req.exam_date,
        plan_days=plan_days,
        total_days=len(plan_days),
        summary=summary,
    )


# ===== 导出 =====

class PlanExportRequest(BaseModel):
    subject: str
    exam_date: str
    plan_days: list[dict]
    summary: str = ""


def _disp(name: str, suffix: str) -> str:
    from urllib.parse import quote
    return f"attachment; filename*=UTF-8''{quote(f'{name}{suffix}')}"


@router.post("/export/md")
async def export_plan_md(req: PlanExportRequest):
    """导出复习计划为 Markdown"""
    md = _plan_to_md(req.subject, req.exam_date, req.plan_days, req.summary)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        iter([md.encode("utf-8")]),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": _disp(req.subject, "-复习计划.md")},
    )


@router.post("/export/docx")
async def export_plan_docx(req: PlanExportRequest):
    """导出复习计划为 Word 文档"""
    md = _plan_to_md(req.subject, req.exam_date, req.plan_days, req.summary)
    docx_bytes = _plan_to_docx(req.subject, md)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": _disp(req.subject, "-复习计划.docx")},
    )


def _plan_to_md(subject: str, exam_date: str, plan_days: list[dict], summary: str) -> str:
    lines = [f"# {subject} — 复习计划", f"", f"**考试日期**：{exam_date}"]
    lines.append(f"**复习天数**：{len(plan_days)} 天")
    lines.append("")
    lines.append("---")
    lines.append("")

    for pd_ in plan_days:
        lines.append(f"## 第{pd_['day']}天（{pd_.get('date','')}）：{pd_.get('title','')}")
        if pd_.get("duration"):
            lines.append(f"> ⏱ 建议用时：{pd_['duration']}")
        lines.append("")
        lines.append("**📖 复习知识点：**")
        for kp in pd_.get("knowledge_points", []):
            lines.append(f"- {kp}")
        exs = pd_.get("exercises", [])
        if exs:
            lines.append("")
            lines.append("**✍️ 配套练习：**")
            for ex in exs:
                lines.append(f"- {ex}")
        lines.append("")
        lines.append("---")
        lines.append("")

    if summary:
        lines.append(f"## 💡 复习建议")
        lines.append(f"{summary}")
        lines.append("")

    return "\n".join(lines)


def _plan_to_docx(subject: str, md_content: str) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches, Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    import re

    doc = Document()

    def _set_ea(obj, name="等线"):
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
        rFonts.set(qn('w:eastAsia'), name)

    style = doc.styles['Normal']
    style.font.name = "等线"
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.5
    style.paragraph_format.space_after = Pt(4)
    _set_ea(style)

    for lv in range(1, 4):
        hs = doc.styles[f'Heading {lv}']
        hs.font.color.rgb = RGBColor(0x1B, 0x48, 0x7C)
        _set_ea(hs)

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_after = Pt(20)
    run = title_p.add_run(f"{subject} — 复习计划")
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = RGBColor(0x1B, 0x48, 0x7C)
    _set_ea(run)

    for line in md_content.split("\n"):
        s = line.strip()
        if not s:
            continue
        if s.startswith("### "):
            doc.add_heading(s[4:], level=3)
        elif s.startswith("## "):
            doc.add_heading(s[3:], level=2)
        elif s.startswith("# "):
            doc.add_heading(s[2:], level=1)
        elif s.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.3)
            txt = s[2:]
            run = p.add_run(txt)
            run.italic = True
            run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
            run.font.size = Pt(10)
        elif s.startswith("- "):
            doc.add_paragraph(s[2:], style="List Bullet")
        elif s.startswith("---"):
            pass
        elif s.startswith("**"):
            p = doc.add_paragraph()
            run = p.add_run(s.replace("**", ""))
            run.bold = True
        else:
            doc.add_paragraph(s)

    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.read()
