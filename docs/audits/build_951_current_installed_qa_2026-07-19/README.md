# Build 951 最新安装版交付验收

## 目标

Build 948 已证明跨平台字体和公开源码交付链成立，但用户实际运行的
`/Applications/debrief.app` 仍停留在 Build 936。本轮从当前 Git 提交创建洁净 detached
worktree，重新跑完整 QA DMG 门禁，并把通过验收的应用安全安装为当前版本。

## 洁净构建

- 来源提交：`0484b29e8e7c412dfa0e1f4e6e75f541e81076d6`
- 构建号：951
- 锁定依赖：77 个包
- 完整测试：`775 passed in 43.40s`
- 架构：macOS arm64
- 签名：ad-hoc，本地 QA 专用
- QA DMG：`dist/qa/debrief-0.1.0-951-arm64-local-qa.dmg`
- SHA-256：`16e167a6c7718b8f24e16f6d038674ebd001f44cb962ec3c0d1d472fb9397ef0`

## QA DMG 门禁

Build 951 依次通过：

1. PyInstaller 主程序与无 Qt 练习 worker 构建。
2. ad-hoc 签名、bundle id、版本、arm64 和隐私描述校验。
3. 只读 DMG 挂载与镜像内启动。
4. 练习沙箱、五栏目产品流和课程闯关流程。
5. 本地模型目录、SSE、课程生成、判题、503 恢复和跨进程续学。
6. 三次隔离安装态启动、覆盖安装与数据库保留。
7. 原生前台动画空闲功耗：单核 CPU `3.793%`，RSS 增长 `0 MB`。
8. `debrief` 与 `debrief-exercise-worker` 零新增原生崩溃报告。

## 当前安装版

验收通过后，Build 951 已安装到 `/Applications/debrief.app`。旧 Build 936 没有被删除，保留在：

`/Applications/debrief.app.build936-backup-20260719-200910`

安装后再次从 `/Applications` 运行闯关、五栏目和练习沙箱 smoke，全部通过。随后以真实用户
数据目录启动：

- Agent 恢复：9 家 / 10 个项目，`0.116s`。
- SQLite `integrity_check`：`ok`。
- 当前数据：12 个项目、13,735 条概念、69 个学习节点。
- 字体：选择 PingFang SC；随包加载 Noto Sans CJK SC 与 Ark Pixel。
- 原生崩溃增量：0。
- 历史 `crash.log` 最后修改时间仍为 2026-07-17，本轮没有写入。

非交互 Keychain 读取在 2 秒上限后安全跳过，应用没有卡死、弹窗或明文降级；本轮真实用户
配置中没有可恢复 API Key，因此模型任务保持待配置状态。

## 画面

![Build 951 Agent 入口](01-agent-entry.png)

![Build 951 闯关反馈](02-course-quest-feedback.png)

两张图均由 Build 951 同一洁净提交离屏渲染。课程页保持石墨黑、银白与低饱和灰绿，任务反馈
只使用细线暖色和微弱冷色节点，不再出现旧截图中突兀的高饱和蓝色大色块。锁屏使本轮无法取得安装版实体窗口截图和 AX 树，
因此没有把实体点击写成通过；Build 933 的真实 AX 主链路证据仍有效，但 Build 951 需要在桌面
解锁后补一次同版本复核。

## 剩余边界

- Build 951 实体 AX 点击与真实窗口截图待桌面解锁后补充。
- Windows/Linux 原生包待 GitHub hosted runner。
- 正式公开仓库待项目所有者选择 SPDX `LICENSE`。
- 正式 macOS 分发待 Developer ID 与 Apple 公证。
- 真实供应商计费请求待用户自有 API Key 与预算。
