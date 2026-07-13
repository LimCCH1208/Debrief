# debrief 打包版 GUI 全流程审计（2026-07-13）

## 范围

- 构建产物：`dist/debrief.app`（Apple Silicon）
- 数据：本机既有 debrief 数据，只读浏览；未向任何外部模型发送项目内容
- 操作方式：macOS 实体坐标鼠标点击；Qt 控件的 Accessibility `Press` 仅改变选中态，不能作为路由点击证据

## 已验证路径

| 路径 | 结果 | 截图 |
| --- | --- | --- |
| 项目记忆 | 通过，可恢复真实项目 `screen-assistant` | `01-project-memory-mouse.png` |
| 课程闯关 | 通过，可显示当前课程进度 `1/23` | `02-course-quest.png` |
| 代码证据 | 通过，可显示文件、代码和概念索引 | `03-code-evidence.png` |
| 概念账本 | 通过，可显示跨项目学习状态 | `04-concept-ledger.png` |
| 复盘轨迹 | 通过，空数据时显示明确空状态 | `05-replay-trail.png` |
| 选择大模型 | 通过，支持官方直连、中转 API Base、模型目录和手动模型名 | `06-model-picker.png` |
| 教师设置 | 通过，可切换 Mira / Rowan 与陪伴强度 | `07-settings-teacher.png` |
| Hermes 项目详情 | 通过 | `08-hermes-agent-detail.png` |
| Claude Code 项目详情 | 通过 | `09-claude-agent-detail.png` |

## 本轮发现与修复

真实项目的代码证据页原先显示 `3188 项`，但数据库中这是代码概念的出现次数，并不等于不同概念数量。项目实际包含 667 个不同概念、3188 处证据；独立概念账本中的 5 项则是已经进入学习状态的跨项目知识，并非同一口径。

修复后仅调整代码概念索引的展示层：

- 同名概念合并为一行，保留完整证据总数。
- 页头同时显示 `667 个概念 · 3188 处证据`。
- 每行显示该概念的证据次数和代表文件位置。
- 点击仍跳转到代表证据；提取结果、课程内容、掌握状态和数据库均未改动。

大数据离屏复核见 `03b-code-concept-index-grouped.png`。

## 验证

- `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q tests/test_concept_panel.py`：3 passed
- `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`：388 passed
- `QT_QPA_PLATFORM=offscreen .venv/bin/python tools/render_ui_scenes.py`：完成
- `scripts/build-mac.sh`：完成，生成 `dist/debrief.app`，打包后 smoke 启动通过
- 上一轮真实 GUI 退出后 `lsof -t -a -c debrief` 无残留进程

## 剩余验证缺口

本轮重建完成后 macOS 进入锁屏，Computer Use 无法执行最后一次实体点击，因此新双指标在真实本地数据库上的画面使用等量大数据离屏复核。重建前的五个主路由、模型页、教师设置与两个 Agent 详情页均已完成实体鼠标验证；自动化测试和打包 smoke 已覆盖本轮代码变更。

正式发行仍需要用户的 Apple Developer ID 证书与 notary profile 才能完成签名和公证。

## 751 模型恢复链复核

真实点击 750 版首关时发现：配置没有 API 密钥，界面仍短暂显示“正在连接
DeepSeek”，随后把失败误报为模型格式漂移，只提供重复生成。这会让零基础用户在
同一错误里循环。

751 版修复后：

- 未缓存关卡在启动 worker 前检查真实凭据。
- 左侧完整课程地图和当前关卡选择保持不变。
- 主区明确显示“当前关卡等待模型”，并直接提供“选择复盘模型”。
- 保存模型后恢复刚才的关卡，不退回课程首页。
- 415 项测试、离屏交互渲染、DMG 校验和镜像启动冒烟通过。

效果图：`tools/test_reports/ui_audit/2026-07-13-model-recovery/01-lesson-waits-for-model.png`。
本轮 Computer Use 在读取 751 实体窗口时超时，因此没有把最后一次实体点击列为已完成证据。
