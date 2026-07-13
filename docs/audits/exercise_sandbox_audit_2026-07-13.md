# debrief 练习运行沙箱审计（2026-07-13）

## 发现

旧实现把关键词过滤加 `python -I` 称为“隔离沙箱”，但这不是安全边界：

- `getattr`、`pathlib.Path.write_text()` 等写法可以绕过字符串匹配。
- 子进程仍可继承模型密钥等环境变量，并能读取当前用户文件。
- `capture_output=True` 没有输出上限，持续打印会放大内存占用。
- PyInstaller 包内的 `sys.executable` 是 debrief 可执行文件，不是 Python
  解释器；练习运行会错误地再次启动 App，而不是执行代码。

## 修复

- 新增打包内专用 `--exercise-worker`，在 Qt、数据库和单实例锁启动前执行。
- macOS 子进程通过 `/usr/bin/sandbox-exec` 使用 `deny default` profile：
  只读取系统 Python 运行时、App bundle 和私有临时目录，只写临时目录，
  不开放网络与派生进程。
- AST 前置检查和 worker 二次检查仅允许入门练习所需标准库，拦截动态反射、
  dunder 访问、文件 API 和非白名单模块。
- 子进程环境采用白名单，不继承 DeepSeek 或其他供应商密钥。
- 代码、标准输出和错误输出各限制为 64 KB；同时限制 CPU 时间、文件大小、
  文件描述符、进程数、核心转储和地址空间。
- macOS Seatbelt 不可用时失败关闭，界面显示“安全拦截”，不会降级为不受限执行。
- 正式 Developer ID 发布脚本会从冻结 App 运行 `--exercise-sandbox-smoke`；
  Seatbelt 内的安全代码不能得到预期结果时，发布立即失败。
- 同一 smoke 会在沙箱工作目录外创建哨兵文件，并由可信 probe 尝试读取该文件和
  绑定本机 socket；两项都必须收到系统权限拒绝，否则发布立即失败。

## 验证

- 权限相关定向回归：87 passed。
- 完整离屏回归：462 passed。
- 独立 PyInstaller arm64 构建完成，内部 worker 执行 `math.sqrt(144)` 输出 `12`。
- 同一冻结 worker 对 `from pathlib import Path` 返回 126，并输出明确拦截原因。
- 新构建在隔离数据目录完成数据库初始化、Agent 扫描并按 smoke timer 正常退出。
- 配置检查确认 Seatbelt profile 为默认拒绝，且没有网络 allow 规则。
- 发布 probe 的命令、冻结 worker 入口、文件拒绝和网络拒绝条件均有自动测试。

## 验证边界

当前 Codex 会话本身运行在系统沙箱内，macOS 拒绝在其中再次调用
`sandbox-exec`（`sandbox_apply: Operation not permitted`）。因此本轮没有绕过权限或
弹出授权框；Seatbelt 的实际拒绝仍需在从 Finder 启动的 QA App 中跑一次正式 smoke
验收。发布脚本已强制执行这项 smoke，未通过不能产出正式版本；日常练习路径也会
失败关闭，不会在验证缺口期间执行不受限代码。
