# Build 933 课程入口稳定性验收

## 问题复现

- Build 932 中，使用 macOS Accessibility 触发 `开始当前项目课程` 后，按钮动作返回，但随后窗口状态读取超时。
- 进程没有退出；`sample` 显示主线程仍停留在 `QAccessibleBridgeUtils -> QAbstractButton::click` 发起的同步调用链中，并继续执行项目恢复与文件访问。
- 同一项目的纯业务恢复只需约 60 ms，说明问题是把完整页面恢复放进系统输入回调后产生的事件边界阻塞，不是课程数据本身过大。

## 修复

- `AgentDiscoveryView.project_selected` 使用 `Qt.QueuedConnection` 连接项目恢复。
- `AppNavigationRail.view_selected` 使用 `Qt.QueuedConnection` 连接全局路由。
- 点击回调现在先立即结束，项目读取、课程恢复和页面切换在下一轮 Qt 事件循环执行。
- 没有改变主页、课程地图、课程数据或导航结构。

## 验证

- 新增回归测试：项目和主导航信号发出后，当前页面保持不变；处理下一轮事件后才进入课程。
- 全量测试：`766 passed`。
- 打包门禁：product flow、quest flow、live model、503 恢复、独立进程续学、原生崩溃和 idle power 均通过。
- 安装包：`debrief-0.1.0-933-arm64-local-qa.dmg`。
- 已安装 `/Applications/debrief.app`，`CFBundleVersion=933`，签名校验和可执行文件一致性通过。

## 画面

`01-current-course-route.png` 是本轮安装包沿用的课程地图画面。Build 933 是交互稳定性修复，不改变上一轮已确认的克制石墨色视觉。

## 实机边界

打包完成后的 Mac 会话处于锁屏状态，自动化无法再次读取真实窗口，因此本轮没有把锁屏后的 AX 重放写成“已通过”。安装包级产品流和新增事件边界回归已经通过；下一次可访问桌面时应先重放 Codex 项目入口，再继续新的功能工作。

## 持续验收

- 2026-07-19 再次尝试读取已安装 Build 933 的 macOS Accessibility 状态，系统仍明确返回锁屏，未产生新的窗口证据。
- `check_macos_release_readiness.py` 复核结果为 `local=ready`、`signed=blocked`、`hosted=blocked`。
- 本地环境、原生 arm64、目标架构、版本、Build 933、Git 提交和发布工具均通过。
- 剩余签名阻塞是 Developer ID Application 身份与可认证 Notary profile；托管阻塞是仓库尚未配置 Git origin。当前工作树还含预先存在的未提交审计文件，因此正式发布应从干净 worktree 执行。
