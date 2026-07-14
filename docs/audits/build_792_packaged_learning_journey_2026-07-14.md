# build 792 打包课程全流程与字号验收

日期：2026-07-14
构建：`debrief 0.1.0 (792)`，Apple Silicon `arm64`

## 退出与崩溃结论

本轮发现的 `debrief-2026-07-14-125748.ips` 不是复盘业务崩溃。报告显示父进程为
`codex`，应用从启动到退出约 0.53 秒，主线程在 macOS
`RegisterApplication -> NSApplication -> QApplication` 初始化阶段 `SIGABRT`，尚未进入
debrief 主窗口、项目导入或课程代码。这是从隔离命令环境启动 GUI 时，macOS 图形服务拒绝
注册造成的启动失败。

随后以正常 macOS GUI 权限启动 build 790 和 build 792，均完成真实课程操作并由验收人员
主动 `Command-Q` 退出。build 792 验收结束后 DiagnosticReports 目录没有新增 debrief
崩溃文件。

## 打包应用全流程

在全新隔离目录 `build/journey-792-01` 中创建一个本地三行异步项目和一关两题课程。运行
`dist/debrief.app`，未调用外部模型或发送项目数据，实际完成：

1. 首次启动选择 Mira，并完成三步课程导览。
2. 从课程地图进入第一关。
3. 提交文本题 `trace`，本地证据判分正确，获得 10 XP。
4. 选择题选择 B，本地证据判分正确，再获得 10 XP。
5. 进入归档并完成当前节点，获得 30 XP。
6. 显示 Mira 的整套课程完成全屏反馈。
7. 关闭反馈后，回执显示“课程已完成”，重复归档按钮处于禁用状态。

SQLite 最终只有三条去重学习事件：两条 `exercise_correct` 和一条
`lesson_completed`；总 XP 为 50，连续学习为 1。没有重复课程完成事件。

## 状态与可读性修复

- 最终关归档回执从错误的“下一节点准备中”改为“课程已完成”。
- 归档后禁用完成按钮；控制层同时忽略同一课程节点的重复完成事件。
- 顶部设置、选择模型和重新扫描命令提升到 14px。
- 底部五个主导航标题提升到 14px。
- 导师选择卡正文提升到 12px，普通导览宽度提升到 500px，导师选择宽度保持
  680px，避免放大后拥挤。
- 完成反馈正文提升到 14px，并支持窄窗口换行。

## 验证

- 相关课程、导航、导览、设置和教师测试：99 passed。
- 完整测试：490 passed。
- `git diff --check`：通过。
- DMG 创建、CRC、只读挂载、镜像内启动和私有数据权限 smoke：通过。
- DMG：`dist/qa/debrief-0.1.0-792-arm64-local-qa.dmg`
- SHA-256：`e653979de5f65aea5baca00c59517fe384ad2ea523cf99ef4e02a9b0222179c5`

## 效果图

- `docs/audits/build_792_teacher_selection_2026-07-14.png`
- `docs/audits/build_792_course_complete_2026-07-14.png`
- `docs/audits/build_792_archive_complete_2026-07-14.png`

## 仍未冒充完成的外部条件

- 本轮没有使用真实付费模型凭据，不证明真实供应商的网络、限流和账单行为。
- QA 包为 ad-hoc 签名且未公证；正式分发仍需要 Developer ID 和 Apple 公证 profile。
- VoiceOver 的真实朗读顺序仍需人工听测。
