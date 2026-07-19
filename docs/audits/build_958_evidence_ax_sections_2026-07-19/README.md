# Build 958 代码证据章节辅助功能验收

日期：2026-07-19

安装版：`/Applications/debrief.app`（`0.1.0 / 958`）

QA DMG：`dist/qa/debrief-0.1.0-958-arm64-local-qa.dmg`

SHA-256：`c8e6774eb204da7d9c9281b52448f3aca79e752e1e328d9c9096cbbf0e65bdc1`

## 修复范围

- 代码证据页初始只向 macOS 辅助功能树暴露主代码工作区，不再提前展开练习台和 200 条概念。
- “练习验证”和“相关概念”改为准确的跳转命令；只有用户选中后，对应章节才进入辅助功能树。
- 原生 AX 激活会改变 `checked` 状态但未必发出 `clicked`。工具栏改为监听 `toggled`，因此鼠标、键盘和 macOS 辅助功能激活走同一条状态路径。
- 再次激活当前工具会收起章节、滚回主工作区，并恢复精简的辅助功能树。

## 实机结果

| 状态 | 可观察结果 |
| --- | --- |
| 默认 | 33 个 AX 子节点；章节说明为“当前仅朗读代码证据与行级复盘”；练习台和概念列表均未暴露 |
| 练习验证 | 按钮 `checked=1`；滚动值从 `0` 到 `680`；章节说明变为“当前朗读代码证据与练习验证”；练习编辑器与运行命令可访问 |
| 相关概念 | 练习自动取消；概念按钮 `checked=1`；滚动值为 `1290`；200 条概念只在此状态进入 AX 树 |
| 再次点击相关概念 | 两个工具均恢复 `checked=0`；滚动值回到 `0`；AX 树恢复 33 个子节点 |

真实操作后 `debrief` 进程仍在，`~/Library/Logs/DiagnosticReports` 自 Build 958 安装以来没有新增 `debrief` 或 `debrief-exercise-worker` 原生崩溃报告。

## 视觉证据

- `01-default-workspace.jpeg`：默认精简工作区
- `02-practice-selected.jpeg`：练习验证章节
- `03-concepts-selected.jpeg`：相关概念章节
- `04-concepts-collapsed.jpeg`：再次点击后收起

## 自动化与发布门禁

- `779 passed`
- 完整产品流程、课程闯关、练习沙箱、本地模型、注入式 `503` 恢复、跨进程续学与 relay 证据通过
- 前台动态空闲：单核 CPU `2.976%`，RSS 增长 `0 MB`
- 原生崩溃门禁覆盖 `debrief` 与 `debrief-exercise-worker`，结果通过

对应源码提交：

- `7605d1f Prune inactive evidence accessibility sections`
- `4fe141c Route accessibility toggles to evidence tools`
