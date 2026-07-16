# Build 863 代码复盘模型入口审计

## 修复

- 代码证据页缺少 API Key 时，不再打开旧版通用设置框。
- “复盘第 N 行”与顶部“选择模型”、课程中断页统一进入 `ModelPickerDialog`。
- 该页面同时支持官方直连、OpenAI 兼容中转站、实时模型目录与手动模型名。

## 自动化证据

- 完整测试：598 passed。
- 打包主流程 smoke 从 Agent 项目入口依次验证课程、代码、概念、轨迹和项目记忆，并真实点击代码复盘按钮，确认缺少 API Key 时触发模型选择页。
- QA DMG：`dist/qa/debrief-0.1.0-863-arm64-local-qa.dmg`。
- SHA-256：`36d728e9a53f60b068b75b418d97d49d7aca4d1a214df6ec09e2a21505c2cf72`。

## 实机证据

- `/Applications/debrief.app` 已更新为 Build 863。
- 从真实 Codex 项目 `quant-New-project-2` 进入代码证据页，点击“复盘第 1 行”，前台打开可访问的模型选择页。
- 两个真实数据库安装前均已 SQLite backup，安装前后 `PRAGMA quick_check` 均为 `ok`。
- 本轮安装和前台操作后没有新增 debrief `.ips` 崩溃报告。

![代码复盘打开模型选择页](01-code-replay-model-picker.jpeg)
