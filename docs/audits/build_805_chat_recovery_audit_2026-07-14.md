# build 805 聊天复盘恢复审计

## 本轮修复

- 代码复盘聊天把 LLM router 的真实重连事件接入现有 backend progress queue。
- queue 会显示重连原因、等待时间和当前尝试次数，并保持用户选择的模型名称。
- 401/403、429、超时、连接失败和未知错误分别映射为可行动的中文提示。
- 用户界面不再显示 Python traceback 或供应商原始异常文本；当前代码上下文仍保留，可直接重试。
- inline review 使用同一条重试链路，并向 worker 传递当前模型身份。

## 验证

- 聚焦测试：29 passed。
- 全量测试：500 passed。
- 旧的流生命周期、字符计数、线程取消与课程重连测试保持通过。
- arm64 App 构建、ad-hoc 签名与启动 smoke 通过。
- QA DMG：`dist/qa/debrief-0.1.0-805-arm64-local-qa.dmg`。
- SHA-256：`0f549a015914a9e742e3f7a3f1fe9ab1f1589a187763b946649cab2bad33fd58`。
- DMG CRC、只读挂载启动、数据权限及独立练习 Seatbelt smoke 通过；启动后无新增 debrief `.ips/.crash`。

## 剩余边界

本轮故障由测试注入，不等于真实供应商付费账号验收。正式分发仍需 Developer ID 与 Apple 公证。
