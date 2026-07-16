# Build 865 项目上下文去重审计

## 修复

- 当当前项目名称本身就是 `debrief` 时，底部导航不再显示重复的 `debrief debrief`。
- 可见上下文改为 `debrief 当前项目`，项目原名继续保留在 tooltip 与辅助功能说明中。
- 其他项目名称、路由启用状态和课程入口行为保持不变。

## 自动化证据

- 导航与主窗口聚焦测试：12 passed。
- 完整测试：599 passed。
- QA DMG 内练习沙箱、课程闯关、五页面产品主流程和代码复盘模型入口 smoke 全部通过。
- QA DMG：`dist/qa/debrief-0.1.0-865-arm64-local-qa.dmg`。
- SHA-256：`46ba1e3e9ad93e16105151d34f3038b8ad7439b493cb35f6f80ec524fca56781`。

## 实机证据

- `/Applications/debrief.app` 已更新为 Build 865。
- 从 Agent 首页打开 Hermes，再进入其第二个项目 `debrief`，课程路线正常打开。
- 安装版原生 AX 树显示底部品牌为 `debrief 当前项目`，五个项目页面均保持可用。
- 两个真实数据库安装前均已备份，安装前后 `PRAGMA quick_check` 均为 `ok`。
- 本轮观察到一次 Agent 本地索引重建约 133 秒；扫描最终成功并发现 9 家 Agent / 8 个项目，但该异常耗时需要下一轮独立复现和修复。

![Build 865 项目上下文](01-debrief-project-context.jpeg)
