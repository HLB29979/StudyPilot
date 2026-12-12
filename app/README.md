# 学舟 StudyPilot · 鸿蒙客户端

> ArkTS / ArkUI，Stage 模型；手机、平板、2in1 共用一套页面。
> 客户端骨架基于开源项目「知踪 Zhizong」（Apache-2.0），并接入 StudyPilot FastAPI 服务端；来源与修改说明见仓库根目录 `THIRD_PARTY_NOTICES.md`。

## 已实现

```
导入资料 → 上传到 FastAPI（LLM 提取/融合知识点）
        → 端侧 RDB 同步（知识点、题目、计划、作答）
        → 概览 / 知识点 / 知识图谱 / 练习自测 / 错题本
        → 趋势分析 / 学习画像 / 复习计划 / 设置
```

- **8 个功能页**：PC 侧边栏、手机底部导航自适应；深浅色跟随系统或手动切换。
- **端侧 RDB**：课程、知识点、题目、作答、复习任务落盘，离线可看；服务端 ID 通过 `remoteId` 映射。
- **自适应出题**：练习前按画像自动补题；交卷后作答回传服务端计算掌握度。
- **知识图谱**：Canvas 环形布局 + 关系明细。
- **学习画像**：掌握度四档、薄弱点、每个知识点的作答证据，可一键按画像出题。
- **复习计划**：月历、自定义计划、艾宾浩斯轮次、服务端计划同步。

## 目录

```
app/
├── AppScope/app.json5                     # 应用级包名、版本、图标
├── build-profile.json5                    # compatibleSdkVersion 6.1.1(24)
├── entry/src/main/ets/
│   ├── entryability/EntryAbility.ets      # DB 初始化、主题、当前课程持久化
│   ├── pages/Index.ets                    # 主框架：侧边栏 / 底部导航
│   ├── pages/home/HomePage.ets            # 概览、统计、快速入口
│   ├── pages/import/ImportPage.ets        # 课程选择/新建、上传、同步、出题
│   ├── pages/knowledge/KnowledgePage.ets  # 知识点卡片、来源、搜索
│   ├── pages/graph/GraphPage.ets          # Canvas 知识图谱
│   ├── pages/practice/PracticePage.ets    # 练习 / 模拟考 / 解析
│   ├── pages/wrongbook/WrongBookPage.ets  # 错题本
│   ├── pages/trend/TrendPage.ets          # 趋势 / 雷达 / 热力
│   ├── pages/profile/ProfilePage.ets      # 学习者画像
│   ├── pages/review/ReviewPage.ets        # 复习日历与计划
│   ├── pages/settings/SettingsPage.ets    # 服务地址、主题、备份、重置
│   ├── database/AppDatabase.ets           # RDB 建表 + DAO + remoteId 映射
│   ├── service/ApiClient.ets              # HTTP / multipart / 课程接口
│   ├── service/RemoteSync.ets             # 服务端 ↔ 端侧同步
│   ├── service/{Practice,Review,Stats,Weakness,Seed}Service.ets
│   ├── model/{Entities,Knowledge,Remote}.ets
│   └── common/{Config,Theme,Constants,GlobalData,Utils,Format}.ets
├── third_party/zhizong-LICENSE            # 上游 Apache-2.0 许可证
└── entry/src/main/resources/              # 颜色、字符串、图标、页面清单
```

## 先启动后端

```bash
cd backend
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- **模拟器**：服务地址填 `http://10.0.2.2:8000`（默认值）。
- **真机**：手机与电脑同一局域网，填电脑 IP，如 `http://10.100.153.157:8000`。Windows 防火墙需放行 8000 端口。
- 应用内「设置 → 服务端连接 → 保存并测试」，地址会持久化到 `PersistentStorage`。

## 构建与运行

> 本机签名配置在 `build-profile.json5`，含密钥与本地路径，已加入 `.gitignore` 不入库。
> 首次构建请复制 `build-profile.example.json5` 为 `build-profile.json5`，再在 DevEco 中配置自动签名。

### 方式 A：DevEco Studio

1. DevEco Studio → Open → 选择 `app/` 目录。
2. 首次打开等待 Sync / `ohpm install` 完成。
3. Project Structure → Signing Configs → 勾选自动签名（真机需要）。
4. 选择模拟器或真机 → Run。

> 仓库位于 `C:\Users\Public\StudyPilot\app`（纯英文路径），DevEco 可直接编译。
> 若放到含中文的路径，hvigor 会报 `Invalid project path`，请移到英文路径或使用下面的脚本。

### 方式 B：命令行编译

```bat
app\tools\build-hap.bat
```

脚本会把 `app/` 同步到 `C:\Users\Public\StudyPilot-build`（ASCII 路径），调用 DevEco 自带的
ohpm / hvigor 编译，并把未签名 HAP 复制到 `app\dist\`。

需要本机已安装 DevEco Studio；默认路径 `D:\DevEco Studio`，可用环境变量 `DEVECO_HOME` 覆盖。

## 演示脚本

1. 设置 → 服务地址填电脑 IP → **保存并测试**，提示「已同步 N 门课程」。
2. 导入资料 → **＋新建**「数据结构」→ 选择 TXT/PPTX/DOCX/PDF → **开始导入**。
3. 导入成功 → **查看知识点**（来源页码/段落）或 **按画像出 10 题**。
4. 练习自测 → 选课程、题量 → 开始练习 → 交卷 → 看解析。
5. 学习画像 → 查看掌握度与薄弱点 → **按画像出题**。
6. 知识图谱 → 环形关系图；复习计划 → **同步服务端**。
7. 断网或没有 API Key 时，导入页打开 **演示模式**；预置课程库也可作为离线兜底。

## 接口映射

| 页面动作 | 接口 |
|----------|------|
| 课程列表 / 新建 | `GET /api/courses`、`POST /api/courses` |
| 资料列表 / 上传 | `GET/POST /api/courses/{id}/materials`（multipart，支持 `?demo=true`） |
| 知识点与来源 / 图谱 | `GET /api/courses/{id}/knowledge` |
| 自适应出题 | `POST /api/courses/{id}/exercise/generate` |
| 提交作答 | `POST /api/courses/{id}/answers` |
| 学习画像 | `GET /api/courses/{id}/profile` |
| 复习计划 | `GET/POST /api/courses/{id}/plan/tasks` |

## 已验证（2026-11-28，Pura 90 模拟器，API 24）

- 安装启动、手机底部导航、深浅色主题
- 设置页连接后端并同步课程；当前课程写入 RDB meta，重装后可恢复
- 导入页课程选择、资料列表、演示模式
- 手机版知识点页（学科切换、搜索、题目数）
- Canvas 知识图谱（单知识点节点 + 关系明细）
- 按画像自动出题 → 答题 → 交卷 → 逐题解析
- 作答回传服务端 → 画像页掌握度/薄弱点更新
- 复习计划同步服务端任务到日历；完成/顺延/删除/新建均回传服务端（PUT/DELETE/POST 实测通过）

界面截图见 `docs/images/ui/`。

## 已知限制

- 复习计划已双向同步：后端同时接受 PATCH/PUT，客户端用 PUT 回传完成/顺延，删除用 DELETE，新建用 POST；跨设备仍需连接同一个后端实例。
- 出题暂只接选择题；填空/简答的端侧判分与自评待补。
- 拍照 OCR、语音记重点、系统卡片、跨设备分布式同步未实现。
- 单文件客户端上限 20MB（后端 50MB），避免一次性读入内存过大。
- 扫描版 PDF 没有文字层，当前无法提取。
