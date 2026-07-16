# Build 864 设置表单可读性审计

## 修复

- 明确使用 `QFormLayout.AllNonFixedFieldsGrow`，避免 macOS 默认表单策略把模型字段压缩在左侧。
- 模型名、API Base、Token 与温度字段占满可用内容宽度；长模型路由和中转站地址不再在首屏截断。
- 表单字段、标签、模型选择入口与保存提示各提高一级字号，保留原有留白、黑场和冷色设计语言。

## 自动化证据

- 完整测试：598 passed。
- QA DMG 内练习沙箱、课程闯关、五页面产品主流程和代码复盘模型入口 smoke 全部通过。
- QA DMG：`dist/qa/debrief-0.1.0-864-arm64-local-qa.dmg`。
- SHA-256：`eb690cf865f49dea616f715037fd5a36e7113575dcde3fd1b208aa3e52e334bf`。

## 实机证据

- `/Applications/debrief.app` 已更新为 Build 864。
- 安装版设置窗口完整显示 `deepseek/deepseek-v4-pro` 和 `https://api.deepseek.com/v1`。
- macOS 原生 AX 树包含模型名称、API Key、API Base、最大输出 token、温度、选择大模型、保存和取消。
- 两个真实数据库安装前均已 SQLite backup，安装前后 `PRAGMA quick_check` 均为 `ok`。

![Build 864 设置表单](01-settings-wide-fields.jpeg)
