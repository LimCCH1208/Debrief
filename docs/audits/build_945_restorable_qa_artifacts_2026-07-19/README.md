# Build 945 可恢复三平台 QA 产物

## 问题

`Cross-platform CI` 原本把 PyInstaller 的 `dist/debrief/` 目录直接交给
`actions/upload-artifact`。GitHub 官方说明普通 artifact 上传不会保留文件权限，目录会恢复为
`755`、文件会恢复为 `644`；需要保留权限时应先创建归档再上传：

- https://github.com/actions/upload-artifact#permission-loss

这不是抽象风险。本轮 macOS arm64 产物中：

- one-folder bundle 有 48 个符号链接；
- `.app` bundle 有 123 个符号链接；
- `debrief` 与 `debrief-exercise-worker` 都依赖可执行位。

直接上传目录可能产生“CI 构建成功、下载后不能运行”的假交付。

## 修复

新增 `scripts/package_cross_platform_qa.py`，由每个原生 runner 在冻结产品流程通过后执行：

- Windows：创建包含 `debrief.exe` 与练习 worker 的 ZIP；
- macOS：使用 `ditto` 创建保留 bundle、资源和符号链接语义的 ZIP；
- Linux：创建保留可执行位和符号链接的 TAR.GZ；
- 三个平台都会立即解包，检查主程序、练习 worker、POSIX 可执行位与符号链接数量；
- 每份产物同时生成 SHA-256 和机器可读 JSON；
- GitHub 仅上传已经完成内部归档的 `dist/qa-artifacts/`，外层 artifact 关闭重复压缩。

## 干净公开仓库验证

从提交 `8a72bc9074b251fb8da375717b77781c71ebf1f0` 导出独立公开仓库：

- 公开根提交：`2bd774be5dfa7ef6d14a03782abfbfca79bf3ea7`
- frozen sync：77 个包
- 三平台矩阵同款测试：`722 passed in 39.09s`
- PyInstaller macOS arm64 构建：通过
- 冻结课程、五栏目、沙箱和本地模型流程：通过
- macOS ZIP 解包验证：通过
- 恢复后的符号链接：123，与源 `.app` 一致
- QA ZIP：70,550,068 bytes
- SHA-256：`137242565f22342abeca916b7c7fa733f2d76b3a430dff6020bf7047345119bf`
- 独立公开 Git 工作树：洁净

主仓库完整回归为 `771 passed in 21.17s`。

## 边界

本机只产生 macOS arm64 的实体归档；Windows ZIP 和 Linux TAR.GZ 的归档逻辑与权限契约已由
单元测试覆盖，但它们的真实 PyInstaller 产物仍必须由 GitHub 对应 hosted runner 生成并解包
验证。正式发布目标仍受 remote、SPDX `LICENSE`、Developer ID 和 Apple 公证外部条件约束。
