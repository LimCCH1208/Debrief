# Build 1059 Cursor 项目发现验收

日期：2026-07-20

源码提交：`e9dc39f3853dacf7b20070a4eb3e021dd94d0101`

安装版本：`CFBundleVersion=1059`

## 问题与根因

Cursor 在 macOS 上会把 `/Users/a1-6/Documents/debrief` 编码为
`Users-a1-6-Documents-debrief`。旧的 `_decode_path` 只识别以 `-` 开头的
POSIX 编码目录，导致专用 Cursor 扫描器丢弃真实项目。

本轮补充了无前导分隔符的常见 POSIX 根目录识别，并加入对应回归测试。

## 可观察结果

- Cursor 项目从 `0` 恢复为 `4`。
- `debrief` 项目重新出现在 Cursor 详情页。
- `debrief` 匹配到 `16` 条本地 Cursor 轨迹。
- 全部 Agent 扫描结果从 Build 1058 的 `9 家 / 10 个项目` 恢复为
  Build 1059 的 `9 家 / 14 个项目`。
- 5 次发现耗时中位数为 `0.1098s`。

![Cursor 项目详情](01-cursor-projects.png)

## 验证

- 定向测试：`52 passed`。
- 源码全量测试：`852 passed in 24.04s`。
- 干净工作树全量测试：`852 passed in 45.09s`。
- 安装版烟测：退出码 `0`，日志见 `installed-smoke.txt`。
- 安装版扫描：`9 家 / 14 个项目`。
- DMG：`dist/qa/debrief-0.1.0-1059-arm64-local-qa.dmg`。
- SHA-256：`90b36b29b6baa560db40362f3e86f83ac50169f19cd9aec84634e9b8840e6458`。
- 数据保留重装、练习沙箱、课程流程、模型故障恢复、同进程与跨进程恢复均通过。
- 原生崩溃门禁通过，`debrief` 与 `debrief-exercise-worker` 均无新增崩溃报告。
- 前台动态待机：CPU `2.256%`（单核口径），RSS `283.656 MB`，增长 `0 MB`。

## 安装与回退

- 当前安装：`/Applications/debrief.app`，Build 1059。
- 回退副本：`/Applications/debrief.app.build1058-pre1059-20260720-1847`。
