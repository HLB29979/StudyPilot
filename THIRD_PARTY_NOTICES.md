# 第三方组件与开源许可声明

本项目（学舟 StudyPilot）为《软件工程原理应用》课程设计原型。按课程要求，允许复现和改造优秀开源项目；以下组件在复现基础上做了实质性修改，并按原许可证保留声明。

## 1. 知踪 Zhizong（鸿蒙学习盲点追踪）

- **上游项目**：`Menquan754/zhizong-harmonyos-learning-tracker`
- **上游地址**：https://github.com/Menquan754/zhizong-harmonyos-learning-tracker
- **许可证**：Apache License 2.0（全文见 `app/third_party/zhizong-LICENSE`）
- **获取时间**：2026-11-28（上游 main 分支）
- **复现范围**：鸿蒙客户端工程骨架、深浅色主题、侧边栏布局、RDB 数据层、练习/错题/趋势/复习页面及其服务代码。
- **本项目所做修改**：
  1. 应用名与包结构改为「学舟 StudyPilot」，新增「导入资料」「知识图谱」「学习画像」三个页面；
  2. 在 RDB 的 subject / knowledge_point / question / review_task 表增加 `remoteId` 字段，与 StudyPilot FastAPI 服务端的字符串 ID 建立映射；
  3. 新增 `service/RemoteSync.ets`，实现课程、知识点、题目、作答、计划、画像的服务端同步；
  4. 练习页接入「按画像出题」与作答回传；复习页接入服务端计划同步；
  5. 新增响应式底部导航，适配手机窄屏；
  6. 移除上游的示例课程种子数据入口（保留离线兜底数据，用于断网演示）。
- **修改文件**：`app/entry/src/main/ets/` 下对应文件头部的注释已标注来源；新增文件为本项目自研。

## 2. 华为官方教育行业模板（参考）

- **上游项目**：`AppGalleryConnect/agc-template-market-harmonyos-demos`
- **上游地址**：https://github.com/AppGalleryConnect/agc-template-market-harmonyos-demos
- **许可证**：Apache License 2.0
- **使用方式**：仅参考其教育（备考）模板的页面组织与答题组件交互，未直接拷贝源码。

## 3. 运行与构建依赖

| 组件 | 用途 | 许可证 | 是否随应用分发 |
|------|------|--------|----------------|
| HarmonyOS SDK / ArkUI / DevEco Studio | 编译与运行时平台 | 华为闭源 SDK 许可 | 否（系统运行时） |
| @ohos/hypium、@ohos/hamock | 单元测试框架（devDependency） | Apache-2.0 | 否（仅测试） |

> Apache-2.0 义务提示：分发修改后的源码时需保留本文件与 `app/third_party/zhizong-LICENSE`，并在修改过的文件中说明修改内容。本项目未使用上游商标，也未暗示华为或上游作者背书。
