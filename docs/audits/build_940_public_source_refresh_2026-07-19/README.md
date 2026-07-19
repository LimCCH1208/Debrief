# Build 940 公开源码与独立仓库验收

## 本轮范围

在不读取或修改用户未提交视觉文件的前提下，从提交
`2d4c4abbfb6248cd59d4a16dc92fd5308e37a41e` 建立隔离 worktree，重新执行公开源码审计、
独立 Git 仓库导出、依赖同步、完整测试、Git 完整性检查、bundle 与源码归档校验。

## 发现并修复

1. 800 ms 低功耗动画测试只等待 850 ms，在负载较高的 CI 中偶发错过定时器触发。
   测试现在直接触发已连接的 timeout 信号，同时继续验证间隔、显示启动和隐藏停止契约。
2. 公开仓库中的源码审计测试错误地要求存在内部仓库才有的 100 多个排除文件，并把
   `LICENSE` 缺失写死。测试现在同时接受内部工程仓库和公开快照，也允许未来选择许可证。
3. `uv run pytest` 不会自动把仓库根目录加入模块搜索路径，导致 `tools/` 与 `scripts/`
   相关测试在干净环境收集失败。测试配置现在同时加入仓库根目录与 `src/`。
4. `Public source release` 工作流现在会在生成 artifact 前，对导出的独立仓库执行 frozen
   依赖同步和公开源码、跨平台交付测试；导出仓库自身不再是未验证产物。

## 验证结果

- 内部仓库全量测试：`767 passed in 21.40s`，使用 `uv run pytest` 且不设置 `PYTHONPATH`。
- 公开源码审计：236 个公开文件，910 个内部文件排除，5,703,931 bytes，零违规。
- 独立公开 Git 仓库：237 个 tracked 文件（含 `PUBLIC_SOURCE_MANIFEST.json`），工作树洁净。
- 独立仓库 frozen sync：77 个依赖成功安装。
- 独立仓库发布测试：`14 passed`。
- 独立仓库全量测试：`767 passed in 42.51s`。
- `git fsck --full --strict`、`git bundle verify` 和归档 manifest 检查全部通过。
- 技术状态：`technical_ready: true`。
- 发布状态：`publish_ready: false`，唯一当前本地原因是尚未选择 `LICENSE`。

## 本地产物

产物位于 `dist/public-source-preflight-2d4c4ab/`：

- `debrief-public-source.bundle`：完整独立 Git 历史，可用 `git clone` 恢复。
- `debrief-public-source.tar.gz`：公开源码归档。
- `PUBLIC_SOURCE_MANIFEST.json`：导出来源与文件统计。
- `public-source-report.json`：公开源码技术审计报告。
- `SHA256SUMS`：以上文件的 SHA-256。

## 外部边界

- 根目录仍没有项目所有者明确选择的 SPDX `LICENSE`，因此不能称为正式公开发布。
- 当前仓库没有 Git remote，尚无 GitHub Windows、macOS、Linux hosted runner 结果。
- Windows AppContainer 与 Linux Bubblewrap 仍需在对应 hosted runner 上完成拒绝探针。
- Developer ID、公证凭据和真实供应商计费请求不属于本轮可自行批准的边界。
