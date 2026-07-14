# build 797 打包练习沙箱真机门禁

日期：2026-07-14
构建：`debrief 0.1.0 (797)`，Apple Silicon `arm64`

## 本轮发现

此前的源码测试只能证明 AST 过滤、命令构造和失败关闭逻辑，不能证明冻结后的 App
真的能在 Seatbelt 中执行。正常 macOS 权限下运行 build 792 的正式 smoke 后，安全代码
worker 在 `dyld4::CacheFinder` 阶段 `SIGABRT`。继续定位发现，旧实现复用了完整 GUI
可执行文件，PyInstaller 的 PySide6 runtime hook 会在练习代码之前访问通知中心、共享内存
和用户编码文件；逐项放权会破坏最小权限边界。

## 修复

- 新增独立冻结 helper：`debrief-exercise-worker`。
- helper 只收集标准库和 `exercise_sandbox`，不包含 PySide6、LiteLLM 或其他 GUI/模型依赖。
- 主 App 只负责创建私有临时目录、生成 Seatbelt profile 和收集有界输出。
- Seatbelt 只允许读取系统运行时、App bundle 与私有工作目录，只允许写工作目录，不包含
  任何网络 allow 规则。
- 对 App 路径祖先只开放精确 `file-read-metadata` literal，不开放目录内容。
- `/var` 临时目录在进入 profile 和 worker 前统一解析为 `/private/var` 物理路径。
- macOS CI 和 QA DMG 脚本都会验证 helper 存在、为 arm64、不链接 Qt，并实际运行 smoke。

## 真机证据

- build 797 helper 大小约 1.75 MB，`otool -L` 只有 `libSystem` 与 `libz`。
- 从正常 macOS 权限直接运行冻结 App：`exercise sandbox smoke passed`。
- smoke 中安全代码 `math.sqrt(144)` 输出 `12`。
- 同一 profile 下，工作目录外哨兵文件读取被系统拒绝。
- 同一 profile 下，本机 socket 绑定被系统拒绝。
- 从挂载后的 QA DMG 再次运行相同 smoke：通过。
- 挂载镜像内主 App 启动、数据库初始化与 `0700`/`0600` 私有权限 smoke：通过。

## 自动化与交付物

- 定向沙箱、打包和发布测试：25 passed。
- 完整测试：490 passed。
- DMG：`dist/qa/debrief-0.1.0-797-arm64-local-qa.dmg`
- SHA-256：`9a88ab0ce186a88b3b5118312a9eecbba54788d40b7d7fb6a994c548c5e3a246`

## 边界

该 QA 包仍为 ad-hoc 签名且未公证。正式 Developer ID 构建会在
`scripts/release-mac.sh` 中重跑同一 smoke，未通过不能进入公证与发布步骤。
