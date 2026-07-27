# Build 1350 中转站地址重置验收

- 源码提交：`efb99cf2`（`Clear official endpoint when selecting a relay`）
- 安装位置：`/Applications/debrief.app`
- 安装版本：Build 1350
- 全量测试：`1175 passed`
- 原生崩溃门禁：通过，无新增 `debrief` 或 `debrief-exercise-worker` 崩溃报告
- 前台动态功耗：约 `3.024%` 单核 CPU，8 秒内 RSS 增长 `0.047 MB`

## 修复

从官方服务切换到“自定义中转站”时，如果当前 API Base 属于官方端点，立即清空 API Base、API Key、模型 ID 和旧授权状态。用户自行填写过的真实中转站地址仍会保留。

## 实体复验

在已安装的 Build 1350 中从“DeepSeek 官方”切换到“自定义中转站”，确认：

- API Base 为空；
- API Key 为空；
- 模型 ID 为空；
- 数据发送授权未勾选；
- “使用选中的复盘模型”保持禁用，并提示先填写 API Base；
- 取消对话框后，临时切换未写入真实配置。

![Build 1350 中转站切换结果](01-installed-relay-reset.jpeg)
