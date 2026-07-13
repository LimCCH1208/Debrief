# debrief macOS Keychain 迁移审计（2026-07-13）

## 范围

仅检查和迁移 debrief 已配置的模型 API 密钥。审计过程不打印密钥，不把密钥放入
进程参数，不发送项目、代码或用户内容。

## 迁移前

- 用户配置：`~/Library/Application Support/debrief/config.json`
- JSON 中存在明文回退密钥。
- 文件权限为异常的 `0700`。
- Keychain service `com.debrief.app.llm-api-key` 尚无条目。

## 执行结果

使用产品自身 `MacKeychainSecretStore` 完成迁移：

- Keychain 条目写入成功。
- JSON 中的 `api_key` 已移除。
- 配置文件权限已纠正为 `0600`。
- 配置模型和官方 API 地址保持不变。

## 锁屏边界

迁移后尝试执行一次零计费 `/models` 元数据验证。由于 Mac 当时处于锁屏状态，
登录 Keychain 按系统策略没有返回密钥；请求在 HTTP 发送前因空 Authorization 被
本地客户端拒绝。因此没有外部请求、模型 token 或费用产生。

这不是回退到明文的理由。真实供应商连接验证应在用户解锁 Mac 后使用同一个
Keychain 条目完成。
