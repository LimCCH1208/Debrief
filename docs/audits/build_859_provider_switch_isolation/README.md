# Build 859 模型供应商切换隔离审计

## Build 858 实机复现

真实配置保存过 DeepSeek provider、官方 API Base 和 `deepseek/deepseek-v4-pro` 模型。打开模型页后切换到 OpenAI 官方：

- API Base 正确变成 `https://api.openai.com/v1`。
- 模型字段错误地继续保留 `deepseek/deepseek-v4-pro`。
- 同一实现也会保留旧 provider 的隐藏 API Key；若用户继续读取目录，旧密钥可能被发送到新端点。

## 修复

- 初次打开页面时保留历史 provider、模型与本机密钥，支持原服务恢复。
- 用户真正切换 provider 时，清空旧 API Key、模型、筛选文本和模型目录。
- 官方 provider 仍自动切换到自己的 API Base。
- 新 provider 需要重新输入 Key 并读取或填写模型，避免生成跨供应商错误路由。
- 读取模型目录期间锁住 provider、API Base、API Key 和读取按钮，避免旧请求结果灌入已切换的服务；取消按钮保持可用。

## 自动验证

- `python -m compileall -q src tests`
- `QT_QPA_PLATFORM=offscreen python -m pytest tests -q`
- 结果：589 项测试全部通过。

## 对照图

![Build 858 切到 OpenAI 后仍残留 DeepSeek 模型](00-build858-stale-provider-state.jpg)

## Build 859 安装版验收

- 产物：`dist/qa/debrief-0.1.0-859-arm64-local-qa.dmg`。
- SHA-256：`4a7c9c8982458e27bdde464f9011765b01ec93554e6b4177f131b060fc0bb096`。
- 通过 arm64 构建、ad-hoc 签名、DMG CRC、只读镜像启动、复制安装、第二次启动、练习沙箱 smoke 和课程闯关 smoke。
- `/Applications/debrief.app` 已更新为 Build 859；替换前使用 SQLite backup 备份真实数据库，替换后代码签名结构有效。
- 安装版打开真实 DeepSeek 历史配置，临时填入未保存的 QA Key，再切换到 OpenAI 官方：API Base 变成 OpenAI 官方地址，Key、DeepSeek 模型与旧目录全部清空，提交按钮恢复禁用。
- 最后取消页面，真实配置仍保持原样，QA Key 未持久化。

![Build 859 切换到 OpenAI 后旧凭据和模型已清空](01-build859-cleared-provider-state.jpg)
