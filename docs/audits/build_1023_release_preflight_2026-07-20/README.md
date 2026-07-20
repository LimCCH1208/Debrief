# Build 1023 clean release preflight

## 结论

从提交 `56cfdfdb6fc4379b38b452f9c01f25ed3d264b4b` 创建独立 detached
worktree 后，正式发布预检确认：当前源码具备本地构建条件，公开源码技术边界也通过；
正式发布仍受四项外部条件阻塞，不能标记为完成。

临时 worktree 在检查前后均为干净状态，报告写入后已通过 `git worktree remove`
移除。主工作区中用户已有的未跟踪审计目录和截图修改没有被纳入或清理。

## macOS 发布预检

机器可读报告：`release-readiness.json`

通过：

- macOS 原生 arm64 主机；
- arm64 发布目标；
- 项目版本 `0.1.0`；
- 所有发布命令可用；
- 单调构建号 `1023`；
- Git 提交可用；
- 独立工作树干净；
- `local_build_ready=true`。

未通过：

- `DEBRIEF_CODESIGN_IDENTITY` 未配置；
- 当前钥匙串没有 Developer ID Application 身份；
- `debrief-notary` profile 不存在或无法认证；
- GitHub `origin` 未配置。

因此：

```text
local_build_ready=true
signed_release_ready=false
hosted_release_ready=false
```

预检退出码为 `1`，这是 fail-closed 的预期结果。

## 公开源码预检

机器可读报告：`public-source.json`

```text
tracked_files=1430
public_files=246
excluded_files=1184
violations=0
source_dirty=false
technical_ready=true
license_present=false
publish_ready=false
```

公开源码检查退出码为 `2`，唯一发布条件缺口是项目所有者尚未选择 SPDX
许可证。检查未使用 `--allow-missing-license` 或 `--allow-dirty` 绕过正式门禁。

## 报告哈希

```text
public-source.json
37d61a7cd37789a91e0558e0fc3c6ca29e17fd58810907b130317b6fa480ceb8

release-readiness.json
6fc3b2ef419456788f8687c0cbf74629481c9b756c3e9f496452cc895d591a5f
```

## 关闭条件

1. 项目所有者选择许可证并提交 `LICENSE`；
2. 创建目标 GitHub 仓库并配置无凭据的 HTTPS/SSH `origin`；
3. 安装 Developer ID Application 证书及私钥；
4. 创建可认证的 `debrief-notary` profile；
5. 在同一提交上重新执行 `scripts/check_macos_release_readiness.py`、
   `scripts/check_public_source.py` 和正式 `scripts/release-mac.sh`。

在这些报告都通过前，Build 1017 仍是本地 QA 包，不是正式签名、公证或 GitHub
托管发布。
