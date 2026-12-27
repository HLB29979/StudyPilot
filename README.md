# 学舟 StudyPilot 📚

> 《软件工程原理应用》课程设计项目 — 面向大学生备考场景的智能学习伴侣

把散落的课件、笔记、PDF 丢进来，自动整理成知识体系，再基于它出题、排复习计划，形成 **资料整理 → 知识建构 → 习题训练 → 复习计划** 的闭环。

> 本项目此前参加过中国高校计算机大赛 C4-AI 鸿蒙赛道初赛，竞赛相关材料已归档到 `docs/archive-competition/`，与课设无关。

> **开源复现说明**：鸿蒙客户端以 `Menquan754/zhizong-harmonyos-learning-tracker`（Apache-2.0）为骨架复现改造，新增导入资料、知识图谱、学习画像与服务端同步。上游来源、修改范围与许可义务见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

---

## 功能

| 功能 | 状态 | 说明 |
|------|------|------|
| 📄 多格式上传 | ✅ | PPTX / DOCX / PDF / MD / TXT，自动解析正文 |
| 🤖 知识点提取 | ✅ | 调用 LLM 把资料结构化成分层知识点体系 |
| 🔗 多源融合 | ✅ | 多个文件/笔记自动去重、合并成统一知识体系 |
| 🧠 知识图谱 | ✅ | 客户端 Canvas 环形关系图 + 关系明细 |
| 📥 提纲导出 | ✅ | 导出 Markdown / Word 复习提纲 |
| ✏️ 习题生成 | ✅ | 按知识点体系出选择题/填空/简答/大题，含解析，可导出 |
| 📅 复习计划 | ✅ | 输入考试日期，生成每日复习任务表，可导出 |
| 🗂️ 课程数据底座 | ✅ | 课程/资料/来源段落/知识点/题目/作答/计划持久化（SQLite） |
| 📱 鸿蒙客户端 | ✅ | `app/`：导入 → 知识点/图谱 → 练习/错题 → 趋势/画像 → 复习计划，十页完整界面；基于开源「知踪 Zhizong」(Apache-2.0) 复现改造 |
| 👤 学习者画像 | ✅ | 作答事件累计掌握度（待评估/未掌握/模糊/掌握），支持人工修正与重置 |
| 🎯 自适应出题 | ✅ | 按薄弱点分配题量，题目带知识点归属并落库 |
| 🗓️ 桌面服务卡片 | 已接入 | 「今日复习」有两种尺寸，可查看待办、逾期和最近任务，点击打开复习日历 |
| 🔔 主动提醒 | 已接入 | 用户开启后由系统按复习任务时间提醒，同一分钟合并发送 |
| 📲 跨设备 | 已接入 | 同一服务端同步在线课程、选择题和计划，支持鸿蒙应用接续。双机操作见[使用说明](app/README.md#桌面卡片主动提醒与跨设备) |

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

# 4. 打开 API 文档（可选，用于接口调试）
# http://localhost:8000/docs

# 5. 运行单元测试（不调用 LLM，可离线跑）
pip install -r requirements-dev.txt
python -m pytest -q
```

也可直接双击 `backend/run.bat`（Windows）。更详细的图文步骤见 `backend/快速启动指南.txt`。

健康检查：`GET http://localhost:8000/health` 会返回 LLM 连接状态。

**数据存储**：服务启动时自动在 `backend/data/studypilot.db` 建 SQLite 库；设置环境变量 `STUDYPILOT_DB` 可换路径（测试即用临时库）。`backend/data/` 已在 `.gitignore` 中忽略。

### 鸿蒙客户端

用 DevEco Studio 打开 `app/`，同步后运行。在应用「设置」页配置服务地址，模拟器默认使用 `http://10.0.2.2:8000`，真机填电脑局域网 IP。完整步骤、签名与演示脚本见 [`app/README.md`](app/README.md)。

> ✅ 仓库已迁到 `C:\Users\Public\StudyPilot`（纯英文路径），DevEco 直接打开 `app/` 即可编译。若在其他含中文的路径下使用，运行 `app\tools\build-hap.bat` 在 ASCII 临时目录编译。

---

## 目录结构

```
StudyPilot/
├── app/                         # 鸿蒙客户端（ArkTS / ArkUI，Stage 模型）
│   ├── AppScope/app.json5
│   ├── entry/src/main/ets/
│   │   ├── entryability/EntryAbility.ets
│   │   ├── pages/{Index,ImportPage,KnowledgePage,GraphPage,
│   │   │          ExercisePage,PlanPage,ProfilePage}.ets
│   │   ├── service/{ApiClient,FileService}.ets
│   │   ├── model/Knowledge.ets
│   │   ├── common/{Config,Theme,Format}.ets
│   │   └── widget/PlanCard.ets
│   ├── tools/build-hap.bat      # 命令行编译（ASCII 路径）
│   └── README.md                # 运行、签名、演示脚本
├── backend/
│   ├── main.py                  # FastAPI 入口、路由注册、建库、CORS
│   ├── upload.py                # 无状态上传接口（POST /api/upload）
│   ├── api/
│   │   ├── parser.py            # 多格式解析，按页/段返回来源位置
│   │   ├── extract.py           # 分块知识点提取与合并
│   │   ├── merge.py             # 多源融合
│   │   ├── export.py            # 提纲导出（MD / DOCX）
│   │   ├── exercise.py          # 习题生成与导出（带知识点归属校验）
│   │   ├── studyplan.py         # 复习计划生成与导出
│   │   ├── courses.py           # 课程与资料入库
│   │   ├── course_answers.py    # 题目保存、作答提交
│   │   ├── course_exercise.py   # 按画像自适应出题
│   │   ├── profile.py           # 学习者画像与人工修正
│   │   ├── plantasks.py         # 计划任务合并
│   │   ├── course_schemas.py    # 课程底座请求/响应模型
│   │   ├── llm_client.py        # LLM 调用封装（DeepSeek / 通义千问）
│   │   └── models.py            # 通用数据模型
│   ├── core/                    # 与框架无关的纯逻辑
│   │   ├── db.py                # SQLite 建表与事务
│   │   ├── ids.py               # 持久 ID
│   │   ├── mastery.py           # 掌握度规则
│   │   ├── adaptive.py          # 按画像分配题量
│   │   ├── grading.py           # 客观题判分 / 主观题确认
│   │   ├── chunking.py          # 按来源分段切块
│   │   └── kpmerge.py           # 跨来源去重与关系重映射
│   ├── store/repository.py      # SQLite 仓储
│   ├── services/                # 入库与画像编排
│   ├── tests/                   # 55 个单元/接口测试
│   ├── data/                    # 运行时生成的 SQLite 库（已忽略）
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── 快速启动指南.txt
├── docs/
│   ├── coursework/              # 课设交付文档（进行中）
│   ├── tech/                    # 架构与数据底座设计
│   └── archive-competition/     # 竞赛历史材料，与课设无关
├── references/                  # 参考资料：DeepTutor 论文、MOOC 学习路径研究
└── README.md
```

**说明**：服务端只提供 JSON 接口，不含任何网页；界面全部由鸿蒙客户端（ArkTS / ArkUI）实现。

---

## 接口一览

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/upload` | 上传文件并解析提取知识点 |
| POST | `/api/extract` | 纯文本提取知识点（另有 `/demo` 假数据版） |
| POST | `/api/merge` | 多来源知识体系融合（另有 `/demo`） |
| POST | `/api/export/outline` | 导出复习提纲 MD / DOCX（另有 `/demo`） |
| POST | `/api/exercise/generate` | 生成练习题（另有 `/demo`） |
| POST | `/api/exercise/export/{md,docx}` | 导出练习题 |
| POST | `/api/studyplan/generate` | 生成复习计划 |
| POST | `/api/studyplan/export/{md,docx}` | 导出复习计划 |
| GET | `/health` | 服务与 LLM 连接状态 |

### 课程数据底座（持久化）

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/courses` | 新建课程 |
| GET | `/api/courses` / `/api/courses/{id}` | 课程列表 / 详情 |
| POST | `/api/courses/{id}/materials` | 上传资料，分段提取并写入课程（`?demo=true` 走演示提取器） |
| GET | `/api/courses/{id}/materials` | 资料与来源段落统计 |
| GET | `/api/courses/{id}/knowledge` | 知识点、来源位置与关系边 |
| GET | `/api/courses/{id}/questions` | 读取该课程已保存的题目，保留题号和知识点归属 |
| POST | `/api/courses/{id}/questions` | 保存题目并校验知识点归属 |
| POST | `/api/courses/{id}/answers` | 提交作答（事件幂等），返回即时掌握度 |
| GET | `/api/courses/{id}/answers` | 作答记录（可按知识点筛选） |
| GET | `/api/courses/{id}/practice-history` | 按原始练习场次和题序恢复已同步的作答 |
| GET | `/api/courses/{id}/segments/{segment_id}` | 阅读本课程资料中对应的原文段落 |
| POST | `/api/export/document` | 将客户端已预览的内容排版为 Word 文档 |
| GET | `/api/courses/{id}/profile` | 学习者画像：掌握度、依据、薄弱点清单 |
| PUT | `/api/courses/{id}/profile/{kp_id}` | 人工修正掌握度 |
| DELETE | `/api/courses/{id}/profile/{kp_id}/override` | 重置人工修正 |
| POST | `/api/courses/{id}/exercise/generate` | 按画像自适应出题并落库 |
| POST | `/api/courses/{id}/plan/tasks` | 合并计划任务（保留人工调整） |
| GET/POST/PUT/PATCH/DELETE | `/api/courses/{id}/plan/tasks[/{task_id}]` | 查询 / 新建 / 调整 / 删除任务（PUT 与 PATCH 等价） |

各模块都带 `/demo` 端点，返回固定假数据，不烧 token，鸿蒙端联调或现场断网兜底时可用。

---

## 协作须知

- **不要提交 `backend/.env`**：里面是真实 API Key，已在 `.gitignore` 中忽略。新人克隆后从 `.env.example` 复制并填自己的 Key。
- `__pycache__/` 已忽略，不用管。
- 大文件（论文 PDF、caj）放在 `references/`，只在本地保留。

## 技术栈

- **后端**：Python 3.10+ / FastAPI / Uvicorn / Pydantic
- **数据存储**：SQLite（`backend/core/db.py`，服务端数据底座）
- **测试**：pytest 覆盖 55 个服务端用例，Node.js 覆盖 13 个客户端服务逻辑用例
- **客户端**：鸿蒙原生 App（ArkTS / ArkUI，Stage 模型），最小闭环已完成并编译出 HAP
- **LLM**：DeepSeek API（可切通义千问）
- **文件解析**：python-pptx / python-docx / PyMuPDF
