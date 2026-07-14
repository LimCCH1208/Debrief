# build 785 Mac 实机与辅助访问验收

日期：2026-07-14  
分支：`codex/review-crash-and-navigation`  
构建：`0.1.0 (785)`，Apple Silicon (`arm64`)

## 验收范围

- 使用打包后的 `dist/debrief.app`，读取本机真实 `screen-assistant` 项目状态。
- 逐页进入项目记忆、课程闯关、代码证据、概念账本和复盘轨迹。
- 验证无模型密钥时的课程恢复入口和“选择复盘模型”弹窗。
- 检查顶部设置、选择模型、重新扫描命令的实际可读性。
- 通过 macOS Accessibility 树检查主要导航、命令和页面内容。
- 正常关闭客户端，确认本轮没有出现退出崩溃。

## 已通过

- 五个主栏目均可通过真实坐标点击进入，底部导航状态随页面同步。
- 课程页恢复 23 关路线；点击第 1 关后，在缺少模型密钥时显示明确等待状态，不会进入空白页或崩溃。
- “选择复盘模型”可打开模型路由弹窗，包含 provider、API Base、API Key 和连接动作。
- 代码证据页成功加载 `screen-assistant` 的 667 个概念和 3188 条证据。
- 顶部三个命令的字号、图标和点击高度已增大，在 1159 x 768 实机窗口中无重叠。
- 概念账本的“回到代码复盘”和“开始概念练习”已进入 Accessibility 树。
- 五个底部导航、三个顶部命令、课程继续按钮和模型入口均有可读名称。
- 全量测试：`483 passed`。
- `codesign --verify --deep --strict dist/debrief.app` 通过。
- 可执行架构为 `arm64`，`CFBundleVersion` 为 `785`。
- DMG 通过本地 QA 打包、只读挂载和镜像启动检查。
- 客户端正常关闭后，最近 30 分钟未生成新的 `debrief` DiagnosticReports 崩溃文件。

## 剩余缺口

- 概念树的自绘条目仍未被 macOS Accessibility 树完整枚举；当前可读到页面动作，但读不到全部领域、子域和概念行。
- 复盘轨迹空状态视觉正常，但其自绘正文仍未被 macOS Accessibility 树导出。
- 这两个问题不阻断鼠标操作和视觉流程，但在声控/VoiceOver 发布门槛前仍需专项修复。仅增加 `accessibleName` 或容器焦点策略不足以解决 Qt/macOS 的自绘节点导出问题。
- 当前签名为 ad-hoc，尚未使用 Developer ID，也未公证。
- 未使用真实第三方 API 密钥执行付费模型请求；安全存储与模型路由仅完成本地无密钥恢复验证。
- 当前分支尚未推送，因此远端 GitHub Actions 尚无本分支运行证据。

## 产物

- DMG：`dist/qa/debrief-0.1.0-785-arm64-local-qa.dmg`
- SHA-256：`0a381d1df5b7f1819b072a3de64c69584b097a848961e412bcce070eb0d1e4f3`
- 课程实机截图：`docs/audits/build_785_real_ui_2026-07-14.jpg`
- 复盘轨迹截图：`docs/audits/build_785_replay_trail_2026-07-14.jpg`
