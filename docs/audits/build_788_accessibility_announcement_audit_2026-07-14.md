# build 788 Mac 辅助访问播报验收

日期：2026-07-14  
分支：`codex/review-crash-and-navigation`  
构建：`0.1.0 (788)`，Apple Silicon (`arm64`)

## 本轮修改

- 主页面切换后向 Qt/macOS 辅助访问桥发送 `PageChanged`、`ObjectShow` 和 `VisibleDataChanged`。
- 仅当平台已请求辅助访问时，使用 `QAccessibleAnnouncementEvent` 礼貌播报当前页面名称和摘要。
- 新增只读 `tools/audit_macos_accessibility.swift`，用于通过 macOS `ApplicationServices` 枚举运行中客户端的 AX 节点。
- 审计脚本不会请求系统权限；当前进程不受信任时以退出码 3 明确停止，避免系统授权弹窗。

## 证据

- Qt 6.11 文档要求程序化状态变化通过 `updateAccessibility()` 通知辅助技术客户端；本轮事件选择与调用时机遵循该接口。
- PySide6 `QAccessible.queryAccessibleInterface()` 在真实控件结构上可以读取：
  - 概念账本页面、概念谱系列表、领域、子域和概念条目。
  - 复盘轨迹页面、空状态标题、正文、来源、记录和下一步。
- 自动化验证页面变化事件顺序和播报全文，例如：`概念账本页面。共 2 个概念，1 个已固化`。
- 全量测试：`484 passed`。
- 打包客户端真实进入概念账本和复盘轨迹，视觉、导航状态及返回动作无回归。
- 客户端正常退出；最近 30 分钟没有生成新的 `debrief` DiagnosticReports 崩溃文件。
- `codesign --verify --deep --strict dist/debrief.app` 通过。
- 可执行文件架构为 `arm64`。
- DMG 通过 CRC、只读镜像启动和本地 QA 检查。

## 证据边界

- Computer Use 的 macOS AX 输出仍只显示概念账本的动作按钮与复盘轨迹导航，没有枚举大型概念树或轨迹静态正文；该工具输出与 Qt 内部可访问接口结果不一致。
- 当前自动化环境没有启用 VoiceOver，也没有赋予终端 Accessibility 权限，因此本轮没有把“事件测试通过”描述为“已听到真实 VoiceOver 朗读”。
- 发布前仍需在已授权的 macOS QA 会话中运行原生 AX 脚本，并进行一次 VoiceOver 朗读语序验收。
- 当前发行包仍为 ad-hoc 签名，未完成 Developer ID 签名和 Apple 公证。

## 产物

- DMG：`dist/qa/debrief-0.1.0-788-arm64-local-qa.dmg`
- SHA-256：`4bf09b235b17e9164bcbcf71bb7ce4bc2343714222b390be382ca37c0a943cac`
- 实机截图：`docs/audits/build_788_concept_ledger_2026-07-14.jpg`
- 原生审计工具：`tools/audit_macos_accessibility.swift`

