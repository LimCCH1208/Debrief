# debrief macOS CI 门禁审计（2026-07-14）

## 缺口与实现

仓库此前没有 `.github/workflows`，本地测试和 Mac 构建不会在 Pull Request 或主分支提交后
自动复核。当前新增 `.github/workflows/macos-ci.yml`，触发范围为 Pull Request、`main`
分支提交和手动运行。

工作流使用 GitHub 当前标准 `macos-14` M1/arm64 runner，执行：

1. 完整历史 checkout，保证 Git 提交计数可作为稳定构建号。
2. Python 3.11 与 uv 环境安装。
3. `scripts/build-mac.sh` 的完整测试、PyInstaller arm64 构建和启动冒烟。
4. 产品版本、Git 构建号、主程序与练习 helper 的 Mach-O arm64 架构和 bundle 签名失败关闭校验。
5. 验证练习 helper 不链接 Qt，并从冻结 App 运行真实 Seatbelt smoke。
6. 使用 `ditto` 生成 QA App ZIP，完整性通过后上传为保留 14 天的 Actions artifact。

CI 权限只有 `contents: read`，不读取 Developer ID、Notary profile 或模型 API Key；上传的
ZIP 是 ad-hoc QA App，不是公开发行包。正式签名与公证继续由 `scripts/release-mac.sh`
在持有 Apple 凭据的发布机上执行。

GitHub runner 规格依据：
https://docs.github.com/en/actions/reference/runners/github-hosted-runners

## 本地等价验证

- workflow YAML 可解析，沙箱与发布门禁定向测试 25 passed，完整测试 490 passed。
- 旧 build 778 面对 Git 提交计数 779 时返回不匹配，证明陈旧产物会被拒绝。
- 从提交 `cccbc38` 重建后，Git 计数与 `CFBundleVersion` 均为 780。
- `CFBundleShortVersionString=0.1.0`，Mach-O 仅为 arm64，严格 bundle 签名校验通过。
- `debrief-0.1.0-780-arm64-local-qa.zip` 生成成功，`unzip -t` 无错误。
- 同源 QA DMG 完成 CRC、只读挂载与镜像内启动，SHA-256 为
  `9a88ab0ce186a88b3b5118312a9eecbba54788d40b7d7fb6a994c548c5e3a246`。
- build 797 的独立 arm64 练习 helper 仅链接 `libSystem` 和 `libz`；正常权限与挂载 DMG
  两次 Seatbelt smoke 均通过，文件和网络边界由系统实际拒绝。

## 尚未宣称完成的部分

当前只证明 workflow 定义和等价命令在本机 Apple Silicon 环境通过。分支尚未推送，因此
首次 GitHub-hosted `macos-14` 运行、artifact 上传和 Actions 日志仍待远端执行；在获得该
运行记录前，不把本地验证表述成“GitHub CI 已在线通过”。
