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

## 766 真实数据恢复与缺模型链路

- 旧 QA 包在真实窗口中从 `screen-assistant` 的 `PATH 1/23` 点击“继续第 1 关”，
  正确进入“当前关卡等待模型”；点击“选择复盘模型”后打开官方直连、中转 API Base、
  模型目录和手动模型名页面，取消后仍返回同一课程与关卡。
- 766 包因一个无法由当前外层沙箱发送信号的旧 GUI 进程占用，Computer Use 无法重新
  附着。为避免请求额外系统权限，改用真实 SQLite 数据库备份和课程缓存副本做打包 App
  启动验证：成功恢复 `project_id=10`、加载 `screen-assistant` 课程、扫描 9 家 Agent / 8
  个项目，并在 smoke 时限后正常退出。
- 上述启动过程没有模型凭据，也没有发送外部请求。最新包的真实实体点击仍应在下一个
  可控 GUI 会话补验，当前不把离屏启动表述成实体点击通过。

测试过程中另发现 pytest 曾把课程 fixture 写进真实用户课程目录，已通过全局临时 HOME、
独立 `DEBRIEF_DATA_DIR` 和空凭据环境修复。证据见
`test_isolation_and_idle_power_audit_2026-07-13.md`。

本轮课程恢复状态效果图：
`tools/test_reports/ui_audit/2026-07-13-release-walkthrough/01-course-model-recovery.png`。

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

## 771 真实数据五路由与模型恢复复核

build 771 对应源码提交 `0e16015`。使用隔离复制的真实数据目录
`/tmp/debrief-real-state-smoke`，通过 Qt 导航按钮自身执行离屏鼠标点击，不直接调用页面
切换方法：

- 本地 Agent 扫描完成后读取到 9 家 Agent / 8 个项目。
- 项目记忆、课程闯关、代码证据、概念账本和复盘轨迹五个按钮均进入对应页面；每次点击后
  按钮选中态和 `QStackedWidget` 当前页面一致。
- 课程恢复 `project_id=10` 的 `screen-assistant`，首关详情缓存版本过期且没有模型凭据时，
  页面保持完整课程地图并进入“当前关卡等待模型”。
- 点击“选择复盘模型”打开 `MODEL ROUTER`，页面提供自动识别、自定义中转站、OpenAI、
  Claude、Gemini 和 DeepSeek 六种来源；取消后仍返回同一课程与 `lesson_01`。
- 全程没有 API Key，也没有发起外部请求。

截图位于 `tools/test_reports/ui_audit/2026-07-13-build-771-offscreen/`。当前 macOS 会话处于
锁屏状态，Computer Use 被系统拒绝启动 App，因此这组证据只证明 build 771 同提交的真实
数据与 Qt 控件链路，不冒充实体桌面点击。解锁后仍需补一次 Finder/实体鼠标五路由和运行
中关闭验收。
