# Build 1022 real-provider preflight

## 结论

debrief 现在具备可重复、跨平台、不会泄露密钥的真实供应商验收入口：
`scripts/run_real_provider_smoke.py`。当前机器的 DeepSeek 配置未通过官方鉴权，
因此真实计费链路仍未完成，不能标记为已验收。

本轮没有发送项目源码、Agent 对话或本机路径，也没有进入模型生成接口：
模型目录鉴权先返回 `401`，脚本立即停止，`billing_request_count=0`。

## 当前配置（脱敏）

- Provider：DeepSeek 官方
- API Host：`api.deepseek.com`
- 保存模型：`deepseek/deepseek-v4-pro`
- 凭据来源：macOS 钥匙串
- 凭据内容：未读取到报告、日志或终端输出
- 项目数据外发同意：未修改；正式产品仍保持 fail-closed

DeepSeek 官方文档确认 `deepseek-v4-pro` 是当前模型，并规定模型目录使用 Bearer
认证；官方错误码将 `401` 定义为鉴权失败：

- <https://api-docs.deepseek.com/api/list-models>
- <https://api-docs.deepseek.com/updates/>
- <https://api-docs.deepseek.com/quick_start/error_codes>

额外只读检查对 `https://api.deepseek.com/models` 和
`https://api.deepseek.com/v1/models` 均得到 `401`，因此不是 `/v1` 路径拼接问题，
而是当前钥匙串凭据不可用。

## 门禁行为

默认执行只检查本地配置，不联网：

```bash
.venv/bin/python scripts/run_real_provider_smoke.py
```

只有显式加入 `--execute` 才会联网。联网顺序固定为：

1. 用当前 Key 读取模型目录；
2. 确认保存模型确实在目录中；
3. 最多发送一次固定合成消息；
4. 输出最多 32 token，只接受 `ROUTE_OK`；
5. 报告只记录耗时、分片数、字符数和状态，不记录回答正文。

真实执行：

```bash
.venv/bin/python scripts/run_real_provider_smoke.py \
  --execute \
  --max-output-tokens 32 \
  --timeout-seconds 20 \
  --output docs/audits/build_1022_real_provider_preflight_2026-07-20/real-provider-smoke.json
```

本轮退出码为 `3`，机器可读结果见 `real-provider-smoke.json`：

```text
status=model_discovery_failed
failure_code=authentication_failed
network_executed=true
billing_request_count=0
project_data_sent=false
response_content_recorded=false
```

## 自动化验证

```text
34 passed in 1.93s
```

覆盖范围：默认模式零网络、合成请求与 32-token 上限、响应解析、鉴权失败脱敏、
目录中缺少保存模型时禁止进入生成接口，以及现有 LLMRouter / ModelCatalog 回归。

## 关闭条件

用户在 debrief 的“选择模型”页面替换为可用的 API Key 并确认精确端点的数据发送
范围后，重新运行上面的 `--execute` 命令。只有报告同时满足
`status=passed`、`accepted=true`、`billing_request_count=1`，真实供应商门禁才关闭。
