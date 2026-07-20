# Build 1047 课程生成恢复验收

## 本轮修复

- 课程节点生成失败后，恢复页会主动切换到当前关卡，不再被课程地图遮住。
- 恢复页按真实错误给出说明：鉴权、超时、限流、连接故障和模型格式错误不再混为同一个原因。
- “复盘节点中断”改为“生成未完成”，“当前节点生成中断”改为“当前节点暂未生成”，避免把模型故障表达成学习失败。
- 恢复页保留左侧课程路线和当前位置，并提供“重新生成当前节点”与“更换复盘模型”两个明确动作。

## 可见证据

- `lesson-timeout-recovery.png`：确定性超时场景，显示超时原因与对应处理建议。
- `live-model/screenshots/01b-lesson-generation-recovery.png`：最终安装版经本地 OpenAI 兼容 relay 注入连接故障后的真实恢复页。
- `live-model/screenshots/02-network-retry.png` 至 `10-process-restarted-next-lesson.png`：从网络重试、修复路线、结算到跨进程恢复及下一关的完整流程。

## 自动化与安装版

- 源码提交：`0b94fe3caf99`。
- 干净 detached worktree 完整测试：`844 passed`。
- `/Applications/debrief.app`：版本 `0.1.0`，Build `1047`，arm64。
- LaunchServices 真实启动：Agent 扫描 `0.152s`，识别 9 类 Agent / 10 个项目，无 traceback。
- 安装版在线模型流程：课程地图、生成故障、手动恢复、练习、迁移验证、55 XP、跨进程恢复和下一关全部通过。

## 数据、性能与崩溃门禁

- 真实状态兼容审计：Build `1047`，扫描 `0.13s`；源数据库和隔离副本运行前后均未变化。
- Seatbelt 网络拒绝探针通过，无残留进程。
- 前台动态空闲：单核 CPU `2.741%`，RSS 峰值 `290.484 MB`，增长 `0 MB`。
- `debrief` 与 `debrief-exercise-worker` 均无新增原生崩溃报告。

## 安装包

- 本地 QA DMG：`dist/qa/debrief-0.1.0-1047-arm64-local-qa.dmg`。
- SHA-256：`4544e888d7d850b402c529b06a4b5280414a9b4c67c2758d7e62a8a2c0580413`。
- Manifest、功耗与崩溃报告保存在本目录。
- 安装前 Build 1045 回滚副本：`/Applications/debrief.app.build1045-pre1047-20260720-170425`。

## 结论

Build 1047 解决了“生成失败但用户看不到恢复页”和“失败原因表述失真”两个问题。当前课程节点出现模型故障时会保留进度、解释真实原因并给出可执行的恢复动作；本轮不改变课程结构，也不新增产品功能。
