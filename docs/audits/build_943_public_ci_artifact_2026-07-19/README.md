# Build 943 公开源码三平台矩阵契约

## 问题

原有 `Cross-platform CI` 会先审计公开源码范围，但 Windows、macOS、Linux 矩阵随后仍从
内部 checkout 构建。即使三个 runner 全绿，也只能证明内部工程仓库可构建，不能严格证明
用户最终获得的公开源码快照可构建。

## 修复

`public-source` job 现在先生成独立的公开 Git 仓库，并把该仓库作为短期 CI artifact 上传。
三个原生 runner 不再 checkout 内部仓库，而是下载同一个 `debrief-public-ci-source`：

1. 使用锁定的 Python 3.11 和 `uv.lock` 同步依赖。
2. 在 Windows、macOS、Linux 分别运行平台核心测试。
3. 在各平台分别构建 unsigned PyInstaller bundle。
4. 直接运行冻结包的课程、五栏目、沙箱与本地模型 smoke。
5. 上传对应平台的 unsigned QA bundle。

artifact 显式保留隐藏文件，因此 `.env.example`、`.github` 和独立 `.git` 都参与验证；这个
临时公开仓库不继承内部 Git 历史、hooks 或未公开文件。

## 本机等价验证

从提交 `857d21967cd738e81bf8b8998232cd5a9160f75f` 重新导出干净公开仓库：

- 公开仓库根提交：`ccc31944c825a31fbdb97f378df55bc41fc8e4cb`
- 公开文件：236
- 排除内部文件：915
- 公开源码大小：5,705,552 bytes
- `source_dirty: false`
- `technical_ready: true`
- `publish_ready: false`，仅因尚未选择 `LICENSE`
- frozen dependency sync：77 个包
- 矩阵同款测试：`719 passed in 39.26s`
- PyInstaller：macOS arm64 构建成功
- one-folder bundle：142 MiB
- `.app` bundle：143 MiB
- 冻结产品流程：通过

冻结包最终输出：

```text
cross-platform bundle smoke passed: /private/tmp/debrief-ci-clean.LInKDy/dist/debrief/debrief
```

内部仓库完整回归为 `768 passed in 21.43s`。

## 结论与边界

workflow 现在验证的是将要交给开源用户的同一份代码，而不是与其相似的内部 checkout。
本机已证明该 artifact 在 macOS arm64 上可以独立同步、测试、构建和运行。Windows、Linux
以及 GitHub macOS runner 的最终状态仍必须以配置 remote 后的 hosted execution 为准，不能
用本机等价验证代替。
