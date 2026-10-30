from __future__ import annotations

from pathlib import Path
from shutil import copy2

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(r"C:\Users\李芷柔\Desktop\人工智能创新赛")
TEMPLATE = ROOT / "2026中国高校计算机大赛人工智能创意赛初赛（鸿蒙赛道）作品说明文档模板.docx"
OUTPUT = ROOT / "初赛文稿" / "StudyPilot-鸿蒙赛道初赛文稿初稿.docx"


def set_font(run, size=10.5, bold=False, color=None):
    run.font.name = "HarmonyOS Sans SC"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "HarmonyOS Sans SC")
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def shade(cell, fill):
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def set_cell_text(cell, text, bold=False, color=None):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run(text)
    set_font(run, 9, bold, color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def heading(doc, text, level=1):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    paragraph.paragraph_format.space_after = Pt(6)
    run = paragraph.add_run(text)
    set_font(run, 16 if level == 1 else 12, True, (27, 72, 124))
    return paragraph


def body(doc, text, indent=False):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.line_spacing = 1.25
    paragraph.paragraph_format.space_after = Pt(5)
    if indent:
        paragraph.paragraph_format.first_line_indent = Cm(0.74)
    run = paragraph.add_run(text)
    set_font(run)
    return paragraph


def bullet(doc, text):
    paragraph = doc.add_paragraph(style="List Paragraph")
    paragraph.paragraph_format.space_after = Pt(3)
    run = paragraph.add_run(text)
    set_font(run, 10)
    return paragraph


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    header_cells = table.rows[0].cells
    for index, value in enumerate(headers):
        header_cells[index].width = Cm(widths[index])
        shade(header_cells[index], "1B487C")
        set_cell_text(header_cells[index], value, True, (255, 255, 255))
    for row_values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(row_values):
            cells[index].width = Cm(widths[index])
            set_cell_text(cells[index], value)
            if len(table.rows) % 2 == 1:
                shade(cells[index], "EAF2F8")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    copy2(TEMPLATE, OUTPUT)
    doc = Document(OUTPUT)
    doc.add_page_break()

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(12)
    run = title.add_run("StudyPilot 初赛文稿")
    set_font(run, 20, True, (27, 72, 124))
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(16)
    run = subtitle.add_run("基于 HarmonyOS 的全场景智能学习伴侣 Agent")
    set_font(run, 12, False, (89, 89, 89))

    # ===== 一、创意描述 =====
    heading(doc, "一、创意描述（30字以内）")
    body(doc, '基于鸿蒙 Agent 框架的个性化学习伴侣，实现“诊断—学习—练习—反馈”备考闭环。')

    # ===== 二、项目定位与目标 =====
    heading(doc, "二、项目定位与目标")
    body(doc, 'StudyPilot 是一款基于 HarmonyOS Agent 框架的全场景智能学习伴侣，面向大学生期末/考证备考场景，覆盖资料整理 → 知识建构 → 习题训练 → 模拟测试全链路。', indent=True)
    body(doc, '核心目标：将分散的 AI 生成式功能，组织为共享学生画像驱动的学习 Agent，使每次学习行为都影响下一次服务，形成持续进化的个性化备考体验。', indent=True)

    # ===== 三、对标 DeepTutor =====
    heading(doc, "三、设计思想：DeepTutor 架构借鉴与鸿蒙生态替换")
    body(doc, '本项目借鉴 DeepTutor（HKUDS, arXiv 2604.26962）“共享个性化基座 + Agent 原生 + 可组合 Skill 工作流”的架构思想，将其各层对应替换为鸿蒙生态方案。', indent=True)

    add_table(doc, [
        "DeepTutor 组件", "DeepTutor 实现", "StudyPilot 实现", "鸿蒙生态落点"
    ], [
        ["Agent 运行时", "nanobot 多智能体框架", "HMAF 2.0 Agent 编排 + A2A 协议", "HarmonyOS 智能体框架 2.0"],
        ["静态知识锚定", "知识图谱 G + 稠密向量 B", "知识点提取与关系构建", "OCR/文档解析 + 端侧向量索引"],
        ["动态记忆", "三级 Trace Forest", "学生画像（掌握度/错因/偏好）", "鸿蒙账号同步 + 端侧存储 + 卡片"],
        ["技能体系", "nanobot Skill 声明式模块", "5 大教育 Skill", "HMAF 2.0 Skill 注册机制"],
        ["工具层", "RAG / Web / 代码执行", "鸿蒙原生 Tools + MCP 协议", "系统 AI 能力（OCR/语音/视觉）"],
        ["闭环教学", "问题求解 ↔ 问题生成", "诊断→学习→练习→反馈→再规划", "应用层实现"],
        ["主动代理", "TutorBot 自主循环", "主动学习提醒 + 复习推送", "小艺开放平台 + 服务卡片 + 通知"],
        ["多通道", "统一消息总线 12 渠道", "鸿蒙多设备协同", "分布式流转 + 跨端同步"],
        ["Bot 人格", "Soul 模板（多角色）", "学习场景模板", "HMAF 2.0 多 Agent 并行"],
    ], [2.8, 3.8, 4.2, 4.4])

    body(doc, '替换策略：Agent 框架从 nanobot 替换为 HMAF 2.0 + A2A；Skill 机制替换为鸿蒙 Skill 注册；工具层替换为鸿蒙系统 AI 能力；多通道替换为鸿蒙分布式能力。', indent=True)

    # ===== 四、技术架构 =====
    heading(doc, "四、技术架构")
    body(doc, '系统采用四层架构：用户交互层 → Agent 编排层 → Skill 能力层 → 鸿蒙能力层（Tools）。', indent=True)

    add_table(doc, ["层级", "模块", "职责", "关键技术"], [
        ["交互层", "手机/平板/PC/小艺/卡片", "拍照输入、语音提问、碎片刷题、桌面任务展示", "HarmonyOS 多端适配 + 小艺开放平台"],
        ["编排层", "学习编排主 Agent", "意图识别 → 任务分解 → Skill 调度 → 结果融合；子 Agent 间 A2A 协作", "HMAF 2.0 + A2A 协议"],
        ["Skill 层", "5 大教育能力 Skill", "知识图谱 / 学生画像 / 路径推荐 / 题目生成 / 多模态资源；共享统一上下文", "HMAF 2.0 Skill 注册"],
        ["能力层", "鸿蒙系统 AI + LLM", "OCR/语音/视觉/向量检索/LLM 推理/跨端数据同步", "MCP 协议 + 鸿蒙 AI 能力 + 分布式"],
    ], [2.0, 3.5, 6.0, 3.7])

    body(doc, 'Agent 编排层是系统核心：学习编排主 Agent 负责接收用户意图，分解学习任务，调用各 Skill 并融合结果。子 Skill Agent 之间通过 A2A 协议直接通信——例如题目生成 Agent 可向知识图谱 Agent 查询知识点关系，无需经过主 Agent 中转。小艺作为统一语音入口，通过 HMAF 2.0 接入编排层。', indent=True)
    body(doc, 'Skill 层各模块共享统一学生画像上下文（D = Ds 会话历史, Dw 薄弱诊断, Dr 教学反思），形成“诊断→学习→练习→反馈→再规划”的持续闭环。', indent=True)
    body(doc, '工具层通过鸿蒙 MCP 协议统一接入 LLM 推理、OCR 文档解析、语音合成、端侧向量检索等系统 AI 能力，调用方无需关注具体实现细节。', indent=True)

    # ===== 五、核心 Skill 设计 =====
    heading(doc, "五、核心 Skill 设计")
    add_table(doc, ["Skill", "输入", "处理流程", "输出", "对应鸿蒙能力"], [
        ["知识图谱构建", "PPT/PDF/DOCX/笔记图片",
         "文档解析→OCR→LLM 抽取知识点→关系建模→多源融合去重→持久化",
         "结构化知识图谱 + 来源索引",
         "文件管理 + OCR/视觉能力"],
        ["学生画像构建", "答题记录/交互日志/目标",
         "掌握度评估→错因分类→偏好提取→遗忘曲线计算→动态更新",
         "画像 D = (Ds, Dw, Dr) + 薄弱热力图",
         "端侧数据存储 + 账号同步"],
        ["路径推荐", "画像 + 图谱 + 考试日期",
         "先修推导→薄弱排序→时间约束→动态重规划",
         "日/周复习计划 + 优先级排序",
         "元服务卡片（桌面展示）"],
        ["题目生成与诊断", "知识点 + 难度 + 题型",
         "创意生成→模板匹配→验证器检查→答案与解析编写",
         "选择/填空/简答 + 解析",
         "LLM 推理 + 沙盒执行"],
        ["多模态资源生成", "学习目标 + 设备 + 场景",
         "内容适配→格式转换→多端分发",
         "摘要卡/语音讲解/速记卡/微练习",
         "语音 TTS + 卡片 + 分布式渲染"],
    ], [2.4, 2.8, 4.6, 3.2, 2.6])

    body(doc, '场景示例——用户说“帮我复习第三章，明天考试”：编排 Agent 识别意图 → 知识图谱 Skill 输出知识点结构 → 画像 Skill 输出薄弱点 → 路径推荐按“薄弱优先+时间约束”生成计划 → 题目生成针对薄弱点出诊断题 → 答题后画像更新 → 多模态 Skill 生成复习摘要卡推送至桌面。', indent=True)

    # ===== 六、创新点 =====
    heading(doc, "六、核心创新点")
    add_table(doc, ["创新维度", "说明", "差异化"], [
        ["Agent 架构创新",
         '借鉴 DeepTutor “共享个性化基座”架构，全套替换为鸿蒙 HMAF 2.0 + A2A 协议',
         '不是简单调用 LLM，而是完整的 Agent 原生设计'],
        ["鸿蒙原生深度适配",
         'Agent 编排用 HMAF 2.0，工具调用用系统 AI 能力，多端协同用分布式能力',
         '不是“在鸿蒙上跑个 APP”，而是“用鸿蒙能力构建 Agent”'],
        ["主动学习服务",
         '基于画像+遗忘曲线+考试倒计时，自动推送复习任务',
         '从“用户找工具”到“Agent 找用户”'],
        ["多 Skill 可组合",
         '各教育功能封装为标准 Skill，任意组合编排，新增考试类型只需新 Skill',
         '可扩展性强，不依赖单一功能点'],
    ], [2.5, 6.0, 6.7])

    # ===== 七、技术验证进度 =====
    heading(doc, "七、技术验证进度")
    add_table(doc, ["验证项", "状态", "说明"], [
        ["多格式资料解析 + 知识点提取", "[OK] 已具备", "PPT/PDF/DOCX 解析，LLM 抽取知识点"],
        ["多源融合去重", "[OK] 已具备", "多份资料同一知识点自动合并"],
        ["交互式知识图谱可视化", "[OK] 已具备", "知识点关系图 + 展开/收起"],
        ["复习提纲结构化导出", "[OK] 已具备", "生成结构化 Markdown 提纲"],
        ["学生画像构建（掌握度评估）", "[..] 复赛", "基于答题数据的薄弱点追踪"],
        ["个性化路径推荐", "[..] 复赛", "画像驱动的路径生成与重规划"],
        ["题目生成闭环", "[..] 复赛", "生成→答题→诊断→画像更新"],
        ["鸿蒙 HMAF 2.0 接入", "[..] 复赛", "Agent 框架 + Skill 注册 + A2A"],
        ["小艺语音交互", "[..] 复赛/决赛", "语音唤起 + 自然语言意图识别"],
        ["跨设备协同流转", "[..] 决赛", "手机/平板/PC 任务无缝切换"],
    ], [3.5, 2.5, 9.2])

    # ===== 八、作品介绍（800字） =====
    heading(doc, "八、作品介绍（800字以内）")
    paragraphs = [
        '大学生备考常面临资料分散、时间紧、练习不匹配的问题。现有 AI 学习工具多为单点功能——要么只能总结，要么只能出题，缺乏统一的学习者模型，导致“总结的题不会做，做的题不记得错在哪”。',
        'StudyPilot 借鉴 DeepTutor（HKUDS, arXiv 2604.26962）“Agent 原生个性化学习”架构思想，在 HarmonyOS 上构建全场景智能学习伴侣 Agent。系统以 HMAF 2.0 为 Agent 编排框架，通过 A2A 协议实现多 Agent 协作；各教育能力封装为标准 Skill，共享统一学生画像上下文。',
        '系统核心由五大 Skill 构成：知识图谱 Skill 将课件资料解析为结构化知识点关系网；学生画像 Skill 持续追踪掌握度、错因、偏好与遗忘曲线；路径推荐 Skill 依据画像和考试日期生成个性化复习计划并动态重规划；题目生成 Skill 针对薄弱点自动出题并完成诊断反馈；多模态资源 Skill 将学习内容适配为摘要卡、语音讲解和速记练习，覆盖多端学习场景。',
        '技术上，Agent 编排层使用 HarmonyOS 智能体框架 2.0，Skill 间通过 A2A 协议直接协作；工具层调用鸿蒙系统 AI 能力（OCR、语音、视觉），通过 MCP 协议接入 LLM 推理，利用分布式能力实现手机、平板、PC 间任务无缝流转。系统通过小艺语音、元服务卡片和通知系统实现主动学习触达。',
        '初赛阶段已实现多格式资料解析、知识点提取、多源融合、交互知识图谱与复习提纲导出，验证了知识建构链路。复赛将完成学生画像、路径推荐和题目生成闭环，并以鸿蒙原生多端交互验证主动学习体验。StudyPilot 的创新在于将 DeepTutor 的前沿架构设计与鸿蒙生态深度结合，使每次学习行为都服务于下一次服务，实现持续进化的个性化备考。',
    ]
    for text in paragraphs:
        body(doc, text, indent=True)

    # ===== 九、当前 Demo 与后续计划 =====
    heading(doc, "九、当前 Demo 与后续计划")
    add_table(doc, ["阶段", "交付内容", "验证目标"], [
        ["初赛（已具备）", "资料解析、知识提取、多源融合、知识图谱、提纲导出", "验证知识建构与多源融合链路"],
        ["复赛", "学生画像、路径推荐、题目生成闭环、鸿蒙 Agent/Skill 接入", "验证学习闭环与个性化效果"],
        ["决赛", "小艺交互、服务卡片、跨端协同、多模态资源生成", "验证主动服务与全场景体验"],
    ], [3.2, 7.0, 5.0])

    # ===== 十、提交前待补材料 =====
    heading(doc, "十、提交前待补材料")
    bullet(doc, "团队名称、各成员完整信息、指导教师信息与原创性声明签名。")
    bullet(doc, "三张设计稿：资料上传与知识图谱页、个性化学习路径页、鸿蒙跨端/服务卡片页。")
    bullet(doc, "鸿蒙 Agent、Skill、Tool 的最终 API 名称与实现截图；未经核实的能力不写成已完成。")
    bullet(doc, "Demo 截图、测试样例与知识图谱/路径推荐的量化验证指标。")
    bullet(doc, "参考论文：DeepTutor: Towards Agentic Personalized Tutoring (arXiv 2604.26962)。")

    doc.save(OUTPUT)
    print(f"OK - 文稿已生成: {OUTPUT}")


if __name__ == "__main__":
    main()
