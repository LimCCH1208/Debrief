# Build 959 当前公开 Git 导出验收

日期：2026-07-19

来源提交：`516c11a4f5a400512fd6219e85773bd2d2243ae3`

公开仓库提交：`89ce9760e76f3ede470583210295b6457cd5fad2`

## 目标

把 Build 958 已验证的代码证据辅助功能修复同步到独立公开 Git 仓库，并从该仓库重新证明测试、冻结构建、课程主流程、模型故障恢复和制品恢复能力。

## 公开边界

- 公开文件：240 个；生成清单后独立仓库共 241 个文件
- 排除内部审计、运行数据和素材：948 个文件
- 公开体积：22,177,333 bytes
- 技术违规：0
- 来源工作树：公开路径干净；现有未提交内容均位于公开排除范围
- 公开构建下限：959
- `technical_ready=true`
- `publish_ready=false`：根目录仍缺项目所有者选择的 SPDX `LICENSE`

## 独立验证

在 `/tmp` 的空目录中生成独立 Git 仓库并执行：

1. `uv sync --frozen --group dev`，锁定安装 77 个包。
2. 完整测试两次均为 `779 passed`：一次直接执行，一次由冻结构建门禁执行。
3. PyInstaller 生成主程序和无 Qt 的练习 worker；冻结 App 为原生 arm64，`CFBundleVersion=959`。
4. 产品主流程、课程闯关、练习沙箱契约和打包字体检查通过。
5. 回环 OpenAI 兼容服务完成模型发现、课程生成、注入式 `503` 有限重试、修复题和跨进程续学。
6. `debrief` 与 `debrief-exercise-worker` 没有新增 macOS 原生崩溃报告。
7. macOS QA ZIP 保留 123 个符号链接，从临时目录解压后真实启动通过。
8. Git bundle 从空目录克隆后工作树干净，来源提交和 Build 959 下限可独立核对。

## 可恢复制品

制品位于 `dist/public-source/build-959/`，不提交二进制到源码历史：

| 制品 | SHA-256 |
| --- | --- |
| `debrief-public-source-build959.bundle` | `c6485c88e6543a30f2b3a5e23829bc36d5e5fc6b7e9b2453ad793d89e059a31b` |
| `debrief-public-source-build959.tar.gz` | `3493d5197648319ca31818cfc8041a14100679693a2b580fb26a0b83da451c1a` |
| `debrief-macos-arm64-unsigned-qa.zip` | `5dbb89add0f9ea3225c2add7fd9ec44771ca86ba214e929650e748367bcd57f7` |

## 剩余边界

- 许可证属于项目所有者的法律选择，本轮不替用户擅自决定。
- 主仓库仍没有 Git remote，因此 Windows、macOS、Linux 的 GitHub-hosted runner 记录尚不存在。
- 正式 macOS 分发仍需 Developer ID Application 身份与 Apple 公证凭据。
- 真实供应商计费请求仍需用户自有密钥；本轮只使用本地确定性 relay。
