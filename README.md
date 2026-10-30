# 学舟 StudyPilot 📚

> 《软件工程原理应用》课程设计项目 — 面向大学生备考场景的智能学习伴侣

把散落的课件、笔记、PDF 丢进来，自动整理成知识体系，再基于它出题、排复习计划，形成 **资料整理 → 知识建构 → 习题训练 → 复习计划** 的闭环。

> 本项目此前参加过中国高校计算机大赛 C4-AI 鸿蒙赛道初赛，竞赛相关材料已归档到 `docs/archive-competition/`，与课设无关。

---

## 功能

| 功能 | 状态 | 说明 |
|------|------|------|
| 📄 多格式上传 | ✅ | PPTX / DOCX / PDF / MD / TXT，自动解析正文 |
| 🤖 知识点提取 | ✅ | 调用 LLM 把资料结构化成分层知识点体系 |
| 🔗 多源融合 | ✅ | 多个文件/笔记自动去重、合并成统一知识体系 |
| 🧠 知识图谱 | ✅ | vis-network 交互式图谱，直观看到知识点关联 |
| 📥 提纲导出 | ✅ | 导出 Markdown / Word 复习提纲 |
| ✏️ 习题生成 | ✅ | 按知识点体系出选择题/填空/简答/大题，含解析，可导出 |
| 📅 复习计划 | ✅ | 输入考试日期，生成每日复习任务表，可导出 |
| 👤 学习者画像 | 🚧 | 规划中 |
| 🔔 主动提醒 | 🚧 | 规划中 |

---

## 快速开始

**环境要求**：Python 3.10+

```bash
cd backend

# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API Key（每人用自己的，不要共用密钥）
cp .env.example .env
# 编辑 .env，把 DEEPSEEK_API_KEY 换成自己的 Key
# 申请地址：https://platform.deepseek.com/api_keys

# 3. 启动服务
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 4. 浏览器打开
# http://localhost:8000/api/upload
```

也可直接双击 `backend/run.bat`（Windows）。更详细的图文步骤见 `backend/快速启动指南.txt`。

健康检查：`GET http://localhost:8000/health` 会返回 LLM 连接状态。

---

## 目录结构

```
StudyPilot/
├── backend/                     # 全部后端代码（约 3000 行 Python）
│   ├── main.py                  # FastAPI 入口、路由注册、CORS
│   ├── upload.py                # 上传接口 + 整个前端页面（HTML/CSS/JS 内嵌）
│   ├── api/
│   │   ├── parser.py            # 多格式文件解析
│   │   ├── extract.py           # 知识点提取
│   │   ├── merge.py             # 多源融合
│   │   ├── export.py            # 提纲导出（MD / DOCX）
│   │   ├── exercise.py          # 习题生成与导出
│   │   ├── studyplan.py         # 复习计划生成与导出
│   │   ├── llm_client.py        # LLM 调用封装（DeepSeek / 通义千问）
│   │   └── models.py            # 数据模型定义
│   ├── requirements.txt
│   └── 快速启动指南.txt
├── docs/
│   ├── coursework/              # 课设交付文档（进行中）
│   ├── tech/技术架构设计.md      # 架构、模块划分、数据流
│   └── archive-competition/     # 竞赛历史材料，与课设无关
├── references/                  # 参考资料：DeepTutor 论文、MOOC 学习路径研究
└── README.md
```

**说明**：前端没有独立目录，整个单页界面（含样式和交互逻辑）内嵌在 `backend/upload.py` 中，由 FastAPI 直接返回 HTML。

---

## 接口一览

| 方法 | 路径 | 用途 |
|------|------|------|
| GET | `/api/upload` | 返回前端页面 |
| POST | `/api/upload` | 上传文件并解析提取知识点 |
| POST | `/api/extract` | 纯文本提取知识点（另有 `/demo` 假数据版） |
| POST | `/api/merge` | 多来源知识体系融合（另有 `/demo`） |
| POST | `/api/export/outline` | 导出复习提纲 MD / DOCX（另有 `/demo`） |
| POST | `/api/exercise/generate` | 生成练习题（另有 `/demo`） |
| POST | `/api/exercise/export/{md,docx}` | 导出练习题 |
| POST | `/api/studyplan/generate` | 生成复习计划 |
| POST | `/api/studyplan/export/{md,docx}` | 导出复习计划 |
| GET | `/health` | 服务与 LLM 连接状态 |

各模块都带 `/demo` 端点，返回固定假数据，不烧 token，前端联调时可用。

---

## 协作须知

- **不要提交 `backend/.env`**：里面是真实 API Key，已在 `.gitignore` 中忽略。新人克隆后从 `.env.example` 复制并填自己的 Key。
- `__pycache__/` 已忽略，不用管。
- 大文件（论文 PDF、caj）放在 `references/`，只在本地保留。

## 技术栈

- **后端**：Python 3.10+ / FastAPI / Uvicorn / Pydantic
- **前端**：原生 HTML + CSS + JS，vis-network 知识图谱（内嵌于 upload.py）
- **LLM**：DeepSeek API（可切通义千问）
- **文件解析**：python-pptx / python-docx / PyMuPDF
