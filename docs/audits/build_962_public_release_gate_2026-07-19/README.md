# Build 962 公开源码发布门禁验收

日期：2026-07-19

来源提交：`2a03002b698a14669e3da88d50375f7f28ed0d22`

独立公开仓库提交：`4d29efb867a55df8a412bbef40dd4f2f40695a3e`

## 修复

手动 `Public source release` 工作流原先只运行公开边界与跨平台交付两组测试，就会生成源码 artifact。现在该工作流会在独立导出的公开 Git 仓库中：

1. 安装 Linux Bubblewrap 练习沙箱。
2. 运行除 macOS 专属发布检查外的完整产品测试。
3. 使用 PyInstaller 构建冻结桌面应用。
4. 对冻结应用执行项目发现、模型接入、课程闯关、练习沙箱和跨进程恢复冒烟。
5. 仅在上述步骤与许可证、来源提交、干净快照检查全部通过后生成源码 artifact。

发布任务超时由 10 分钟调整为 25 分钟，避免完整验证被旧的短时限中断。

## 本地独立复现

从当前干净提交导出全新的公开 Git 仓库后，按工作流执行：

- 锁定安装 77 个依赖。
- 非 macOS 专属完整测试：`730 passed`。
- PyInstaller 主程序与独立练习 worker 构建成功。
- 冻结产品冒烟通过：`cross-platform bundle smoke passed`。
- 公开仓库工作树保持干净。
- 公开构建下限：962。
- 公开文件：240 个；技术违规：0。

## 当前边界

发布链的产品验证缺口已修复。`publish_ready=false` 仍只表示根目录没有项目所有者选择的 SPDX `LICENSE`；本轮没有绕过许可证门禁，也没有伪造 GitHub hosted runner 结果。

## 证据

- `PUBLIC_SOURCE_MANIFEST.json`

本轮只有 CI 和测试门禁改动，没有 UI 改动，因此不生成效果图。
