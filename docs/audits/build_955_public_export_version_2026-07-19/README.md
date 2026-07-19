# Build 955 公开 Git 导出版本验收

## 目标

验证当前内部仓库可以生成不依赖内部审计、用户数据或私有素材的独立 Git 仓库，并从该
仓库完成依赖同步、完整测试、macOS 冻结构建、产品主流程、真实回环模型和可恢复归档。

## 发现并修复的问题

首次从提交 `98185c07` 导出时，公开仓库会把完整历史压成一个初始提交。macOS 构建号
解析器因此无法再使用内部仓库的 954 次提交，只能退回源码里较旧的 Build 922 下限。
结果是公开冻结 App 的版本低于当前已安装 Build 953，不能形成正常升级链。

提交 `cf0e18d2` 修复了导出契约：

- 导出前使用禁用全局配置、fsmonitor 和 hooks 的 Git 调用读取来源提交数。
- 公开仓库的 `installer/macos-build-number.txt` 固化为来源下限与提交数的较大值。
- `PUBLIC_SOURCE_MANIFEST.json` 记录来源下限、来源提交数和公开构建下限。
- 新增回归测试，防止公开快照再次回落到旧 Build。

## 独立仓库

- 来源提交：`cf0e18d2bf6f5ce84c384b537897d43ef0c337c5`
- 来源提交数：955
- 公开 Git 提交：`7d595fc2bb7fc0437894bc4fe2eda66ec030cefa`
- 公开文件：240 个来源文件，加生成清单后仓库共 241 个文件
- 公开体积：22,171,173 bytes
- 排除内部文件：940 个
- 技术违规：0
- 工作树：干净
- 公开构建下限：955

许可证仍未由项目所有者选择，因此清单保持 `technical_ready=true`、
`publish_ready=false`；本轮没有用技术实现替代法律授权。

## 独立构建与产品验证

在导出的公开仓库中从空环境执行：

1. `uv sync --frozen`，安装锁定的 77 个包。
2. 完整测试：`778 passed in 43.83s`。
3. PyInstaller 构建主程序与无 Qt 练习 worker。
4. 冻结 App `CFBundleVersion=955`。
5. 五栏目产品流和课程闯关 smoke 通过。
6. 回环 OpenAI 兼容服务完成模型发现、SSE 课程生成、503 有限重试、修复题和跨进程续学。
7. Seatbelt 练习沙箱 smoke 通过。
8. `debrief` 与 `debrief-exercise-worker` 零新增原生崩溃报告。

## 可恢复制品

制品保存在 `dist/public-source/build-955/`，不提交二进制到源码历史：

- `debrief-public-source-build955.bundle`
  - SHA-256：`0009a7af99a6be7c1165488d4719bb4b64d63aa076607afeacb533836a108ed4`
  - `git bundle verify`：通过，包含完整公开历史。
- `debrief-public-source-build955.tar.gz`
  - SHA-256：`1f29b8fa380c4eded87e0724eb2ec154271d684ef8915a4cd56d5d000adbef1f`
- `debrief-macos-arm64-unsigned-qa.zip`
  - SHA-256：`e6591ff51f4234a97a8e0e7c45a6c95d1db165d9e07962d92c0e3910ba64cddf`
  - 84,147,861 bytes，保留 123 个符号链接。
  - 从临时目录解压后真实启动通过。

## 剩余边界

- 根目录尚无 SPDX `LICENSE`，不能公开发布。
- 仓库尚无 Git remote，Windows/Linux hosted runner 证据仍缺失。
- 正式 macOS 发布仍需 Developer ID Application 身份和 Apple 公证凭据。
- Build 953 实体 AX 点击仍受当前锁屏影响，本轮没有把离屏流程冒充实体操作。
