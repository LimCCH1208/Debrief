# Build 822 LiteLLM 客户端打包审计

日期：2026-07-15

## 结论

Build 822 将 LiteLLM 的动态子模块收集限制在 debrief 的客户端调用范围，停止主动扫描 proxy、遥测集成、MCP、A2A 和 Anthropic guardrail translation 等未使用路径。PyInstaller 不再因这些可选模块缺少 FastAPI、OpenTelemetry、MCP、Polars 或 boto3 而产生收集告警。

LiteLLM 的顶层客户端初始化仍会静态引用少量 `proxy` 和 `integrations` 公共代码。隔离导入验证证明，硬排除整个命名空间会令 `litellm` 在导入阶段失败，因此本轮没有为了体积数字破坏官方直连或中转站调用链。

## 验证

- 完整测试：522 项通过。
- 模型与发布聚焦测试：77 项通过，覆盖官方模型目录、中转站识别、Bearer 认证、SSE 流式响应、课程骨架、后台队列、教学 harness 与失败恢复。
- 动态收集审计：LiteLLM 子模块从 564 个候选缩减为 386 个，178 个未使用候选不再主动收集；过滤后扫描无可选依赖告警。
- 安装验证：DMG 只读挂载启动、复制安装、覆盖重装、两次启动、用户数据与数据库哈希保留均通过。
- 包信息：`0.1.0 (822)`、`arm64`、bundle id `ai.debrief.app`、ad-hoc 签名。
- DMG SHA-256：`bf1ab835ac18fc69707a7898a2acf5fbed89e31bec2ea09ea5a9067f91e8a075`。

## 体积边界

| 产物 | Build 821 | Build 822 | 变化 |
| --- | ---: | ---: | ---: |
| `debrief.app` | 148,512 KB | 148,344 KB | -168 KB (-0.11%) |
| QA DMG | 72,478,208 B | 72,309,248 B | -168,960 B (-0.23%) |

体积下降很小，因为运行所需的 LiteLLM 静态依赖仍必须保留。本轮主要收益是消除误导性构建告警、缩小动态导入面，并为后续 LiteLLM 升级提供可测试的打包边界。

## 视觉基线

本轮没有修改 UI 源码或资源。视觉基线沿用 Build 821 的实机渲染：[教师选择页](../build_821_resource_integrity_2026-07-15/01-teacher-selection.png)。

## 剩余边界

- 未使用真实供应商密钥发起计费请求；官方直连最终验收仍受外部凭据限制。
- 正式分发仍需要 Developer ID 签名与 Apple 公证。
