# Build 878 模型目录可读性验收

## 复现缺口

全量视觉渲染器没有像正式 App 一样设置平台 UI 字体。macOS 子进程因此反复使用
Qt 的 `Sans Serif` 缺省别名，98 个场景的一轮渲染产生 13 次字体别名初始化。修正
渲染器后，生产端真实的 PingFang 字体又暴露出模型目录的用户可见问题：54px 条目
没有启用换行，`GPT-5 mini` 等名称会被省略，第二行模型 ID 与上下文长度完全消失。

## 实现

- 全场景渲染器使用与正式 macOS App 相同的 `PingFang SC 10pt` 初始化；其他平台
  保持正式启动使用的 `Microsoft YaHei UI` 路线。
- 模型目录启用两行换行并关闭省略模式，条目高度从 54px 调整为 58px。
- 模型名、真实模型 ID 和上下文长度继续使用原生 `QListWidget` 行，保留键盘选择、
  搜索过滤、滚动和辅助功能语义。
- 增加生产字体与两行容量回归测试，防止视觉工具再次掩盖正式 App 的文字截断。

## 验证

- 针对性测试：`35 passed`；模型页专项：`15 passed`。
- 全量测试：`621 passed`。
- 全量视觉审计：`98 / 98` 张 PNG 生成，缺失 `Sans Serif` 别名回退从 13 次降为 0，
  致命错误为 0。
- Qt 6.10 首次初始化固定宽度系统字体时仍报告一次通用 `Monospace` 别名；空 Qt
  应用可独立复现。这是每进程一次的非致命上游提示，不再表述为“零字体提示”。
- QA DMG：`dist/qa/debrief-0.1.0-878-arm64-local-qa.dmg`。
- SHA-256：`a354dd00d5abbe78693a4f79bb9b8888ad5250e5b6d85c7704529c04aa0012cc`。
- arm64、ad-hoc 签名、DMG CRC、挂载启动、覆盖安装、数据库保留、练习沙箱、课程
  闯关、五页面产品链路、实时模型链路和原生崩溃门禁全部通过。
- `/Applications/debrief.app` 已原子更新到 Build 878；Build 877 备份保存在
  `build/install-backups/debrief-build877-pre878-20260717-043110.app`。

## 视觉证据

- [宽版模型目录](01-model-picker.png)
- [760px 最小宽度模型目录](02-model-picker-narrow.png)
- [安装态原生崩溃门禁](installed-native-crash-gate.json)
- [QA 产物清单](qa-manifest.json)

两种宽度下，四个模型的名称、模型 ID 与上下文长度均保持完整；窄版通过原生滚动
容纳更多模型，不再用省略号隐藏路由信息。

## 外部边界

本轮使用本地确定性 relay 验证模型目录和完整教学链路，没有使用用户真实 API Key
发起计费请求。正式 Developer ID、公证与 GitHub-hosted runner 记录仍受外部凭据和
仓库 remote 限制。
