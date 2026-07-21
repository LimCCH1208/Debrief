# Build 1113 模型恢复与等待状态验收

## 本轮目标

- 用户答案已经保存但模型不可用时，课程停在原关卡，不丢答案、不跳关。
- 点击“选择复盘模型”进入真实模型选择页；配置恢复后自动继续当前判分。
- 顶部教学提示、关卡正文和底部状态使用同一套等待模型语义。

## 验收结果

- 定向回归：151 tests passed。
- 完整打包回归：897 tests passed。
- 真实模型流程：`model_key_recovery_verified: true`。
- 进程内重启与独立进程重启均通过，下一关仍可继续。
- 原生崩溃门：无 `debrief` 或 `debrief-exercise-worker` 新崩溃报告。
- 前台动效空闲 CPU：单核 2.298%。
- RSS 峰值：283.953 MB；采样期增长 0 MB。
- 安装替换后，本机项目、5 关课程、当前答案和等待状态均保留。

## 产物

- DMG：`dist/qa/debrief-0.1.0-1113-arm64-local-qa.dmg`
- SHA-256：`d2a959fb2aa58bf4efa1e24935e983307c95efbe58485b5a04bd2654fb5992d6`
- 安装版截图：`installed-build-1113.jpeg`
- 模型恢复截图：`live-model-flow/screenshots/02b-model-key-recovery.png`
- 流程证据：`live-model-flow/journey.json`
- 本地中继请求记录：`live-model-flow/requests.jsonl`

## 可回退备份

- `/private/tmp/debrief-before-1113-20260721-2238.app`
- `/private/tmp/debrief-data-before-1113-20260721-2238`
- `/private/tmp/debrief-replaced-by-1113-20260721-2238.app`

说明：当前本地 QA 包仍为 ad-hoc 签名。旧钥匙串项可能被 macOS 拒绝读取，因此用户需要在应用内重新输入一次 API key；之后使用稳定 v3 凭证身份保存，后续本地替换可继续读取。
