# Build 921 模型切换与课程应用审计

## 问题

模型设置此前只会保存新的 provider、model 和 API Base。已有课程仍显示旧路线，用户无法判断新模型何时开始生效，也没有明确入口让新模型重新编排当前课程。

## 改动

- 模型目录不再在同一列表行重复显示相同的展示名和模型 ID。
- 切换模型后，后续判分和新内容立即使用新路由；已有课程保持不变，避免无提示覆盖学习上下文。
- 已有课程显示“应用新模型”，点击后用新模型重新生成完整课程地图。
- 生成中、成功和失败状态都有明确反馈；失败时保留课程并提供重试入口。

## 真实安装版验收

验收对象：`/Applications/debrief.app`，Build 921，Apple Silicon arm64。

1. 从已有五关课程进入“选择复盘大模型”。
2. 自定义 OpenAI 兼容中转站成功读取 `/v1/models`，列表只显示一次 `debrief-qa-learning`。
3. 保存后，课程页显示“应用新模型”，并说明当前课程不会自动被替换。
4. 点击后，relay 收到新的 `POST /v1/chat/completions`，请求模型为 `debrief-qa-learning`、`stream=true`、状态码 200。
5. 新课程返回后，按钮恢复为“重新编排路线”，课程地图、已归档验证、连续学习天数与 XP 均保持可见。

## 效果图

- `screenshots/01-model-catalog-deduplicated.png`
- `screenshots/02-model-awaits-course-application.png`
- `screenshots/03-model-course-applied.png`

## 验证

- 定向测试：87 passed。
- 完整测试：701 passed。
- `scripts/build-mac.sh`：通过，包括产品主链路、实时模型、跨进程恢复与原生崩溃门禁。
- `scripts/package-mac-qa.sh --skip-build`：通过，包括 DMG 校验、三次安装启动、数据保留、练习沙箱、前台动态功耗和零新增原生崩溃。
- 功耗门禁：单核 CPU 4.441%，峰值 RSS 268.719 MB，增长 0 MB，3 个活动视觉时钟。
- DMG SHA-256：`6685cd11c031b707d0594a0ebb3140581015d76679bc0d7f9f7dd6a39396faec`。

## 外部边界

本轮使用本地 OpenAI 兼容 relay，不产生供应商费用。正式公开分发仍需 Developer ID Application 签名、Apple 公证和真实供应商计费链路验收。
