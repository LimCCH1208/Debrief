# Build 964 Hosted macOS 构建号验收

日期：2026-07-19

来源提交：`8bf4a50541b1e264bd6a4cec2c788db8eadd932b`

## 问题

`macos-release.yml` 原先用 `installer/macos-build-number.txt + github.run_number` 生成默认 `CFBundleVersion`。 committed floor 仍为 922，而当前 Git 提交计数已超过 960；首次 hosted workflow 的 run number 较小时，会生成低于当前源码构建基线的编号。

这不会绕过签名检查，但会让正式发行编号倒退，并使 QA、公开源码和签名发行之间难以核对同一版本。

## 修复

Hosted workflow 现在直接调用唯一的构建号解析器：

```bash
build_base="$(scripts/resolve-mac-build-number.sh)"
build_number="$((build_base + github_run_number))"
```

解析器会先选择 Git 提交计数与 committed floor 的较大值，workflow 再叠加当前 run number。构建号算法不再在 YAML 中复制一份容易漂移的实现。

## 验证

- 发布专项测试：`33 passed`。
- 完整自动化测试：`779 passed`。
- workflow YAML 解析通过。
- Build 964 干净 worktree 的默认基线：964。
- 模拟首次 GitHub run number `1`：候选与解析结果均为 965。
- 无 Developer ID、Notary profile 和 Git `origin` 时，正式预检返回非零。
- 失败预检没有创建 `dist/releases`，保持 fail-closed。

## 剩余边界

构建号断点已经修复。正式 hosted 运行仍需要 GitHub 远端、五个仓库密钥、Developer ID Application 身份和 Apple 公证服务；这些外部条件未被本轮伪造。

## 证据

- `macos-release-readiness.json`

本轮没有 UI 改动，因此不生成效果图。
