# build 789 模型目录协议验收

日期：2026-07-14
分支：`codex/review-crash-and-navigation`
构建：`0.1.0 (789)`，Apple Silicon (`arm64`)

## 本轮修改

- Gemini 官方模型目录按 `nextPageToken` 读取全部页面，每页请求上限 1000 条。
- Anthropic 官方模型目录按 `has_more`、`last_id` 和 `after_id` 读取全部页面，每页请求上限 1000 条。
- 分页最多读取 20 页；重复游标、缺失 Anthropic 下一页游标或异常页数会停止并显示可理解的错误。
- OpenAI、DeepSeek 和自定义 OpenAI 兼容中转站仍保持单次 `/models` 请求，不擅自套用其他厂商的分页协议。

## 官方协议证据

- [Gemini Models API](https://ai.google.dev/api/models)：`GET /v1beta/models` 使用 `pageSize`、`pageToken`，响应提供 `models` 与 `nextPageToken`。
- [Anthropic List Models](https://platform.claude.com/docs/en/api/models/list)：`GET /v1/models` 使用 `limit`、`after_id`，响应提供 `data`、`has_more` 与 `last_id`；`limit` 范围为 1 至 1000。
- [OpenAI List Models](https://platform.openai.com/docs/api-reference/models/list)：`GET /v1/models` 使用 Bearer 鉴权并从 `data` 读取模型。
- [DeepSeek List Models](https://api-docs.deepseek.com/api/list-models)：模型列表使用 Bearer 鉴权并从 `data` 读取模型。

## 验证

- 定向测试：`25 passed`，覆盖 Gemini 两页合并、Anthropic 两页合并、重复/缺失游标、relay 不跟随分页元数据、模型选择对话框和真实 LiteLLM 本地中转站流式链路。
- 全量测试：`489 passed`。
- `scripts/package-mac-qa.sh` 完成 PyInstaller 构建、应用启动冒烟、DMG CRC 校验、挂载后启动冒烟。
- build 789 客户端实机打开“选择复盘大模型”对话框，入口、API Base、API Key、本地保存说明、模型筛选与手动名称控件均可由 macOS 辅助访问树读取；取消后客户端正常退出。

## 证据边界

- 本轮没有使用或传输用户的真实 API Key，因此没有把官方账号直连描述为已验证；官方直连协议由第一方文档和纯本地模拟响应覆盖。
- 自定义中转站由本机 LiteLLM 集成测试覆盖，包括 Bearer 鉴权、`/v1/models`、流式响应、JSON 模式和实时队列状态。
- 当前发行包仍为 ad-hoc 签名，未完成 Developer ID 签名和 Apple 公证。

## 产物

- DMG：`dist/qa/debrief-0.1.0-789-arm64-local-qa.dmg`
- SHA-256：`2b1d62177e9fc7a91f41821a3e7b8e4acd2bc860dd3491c50de4518a54c316c7`
- 实机截图：`docs/audits/build_789_model_router_2026-07-14.jpg`
