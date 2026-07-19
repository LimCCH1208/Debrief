# Build 960 正式发布边界复核

日期：2026-07-19

来源提交：`89a71b99f64b3f537e3c6582021528b664ecd669`

## 目标

在当前提交的独立干净 worktree 中运行正式 macOS 发布预检与公开源码门禁，区分仓库内部缺陷和必须由项目所有者或外部平台完成的发布门槛。

## macOS 正式发布预检

`scripts/release-mac.sh --preflight` 从干净的 detached worktree 解析到 Build 960。

- `local_build_ready=true`
- macOS、原生 arm64、目标架构、版本、发布命令、构建号、Git 提交与干净工作树全部通过。
- `signed_release_ready=false`，仅缺 Developer ID Application 身份与可认证的 Notary profile。
- `hosted_release_ready=false`，另缺 Git `origin`。
- 预检没有暴露新的仓库内发布缺陷，因此本轮没有伪造签名身份、远端地址或公证结果。

## 公开源码门禁

- 公开文件：240 个；排除文件：952 个。
- 公开体积：22,177,333 bytes。
- 公开路径工作树干净，技术违规为 0。
- `technical_ready=true`。
- `publish_ready=false`，唯一原因是根目录尚无项目所有者选择的 SPDX `LICENSE`。

## 剩余外部门槛

1. 项目所有者选择并提交 SPDX 许可证。
2. 创建目标 GitHub 仓库、配置 `origin`，再取得 Windows、macOS、Linux hosted CI 记录。
3. 安装并选择 Developer ID Application 身份，配置 Apple 公证凭据。
4. 使用用户自有供应商密钥完成一次真实计费链路验收。

这些项目需要法律选择、外部账号或付费凭据，不能由本地代码测试替代。

## 证据

- `macos-release-readiness.json`
- `public-source-report.json`

本轮只复核发布边界，没有 UI 改动，因此不生成新的效果图。
