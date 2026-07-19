# Build 941 公开仓库原生打包验收

## 本轮范围

从 Build 940 公开源码产物恢复一个与内部工程仓库无关的全新 Git 仓库，在该仓库中使用
锁定依赖构建 macOS PyInstaller 应用，并直接运行冻结后的可执行文件完成产品流程验证。

## 隔离条件

- 内部来源提交：`2d4c4abbfb6248cd59d4a16dc92fd5308e37a41e`
- 公开仓库根提交：`84f9d6d1a69e5eb714008e89a1e7224bc51e937a`
- 公开仓库 tracked 文件：237
- 公开仓库 Git 状态：洁净
- 构建命令：`uv run pyinstaller installer/debrief.spec --noconfirm --clean`
- 验证命令：`uv run python scripts/verify-cross-platform-bundle.py`

## 构建结果

- `dist/debrief/debrief`：Mach-O 64-bit arm64 可执行文件
- `dist/debrief.app`：macOS arm64 应用包
- one-folder bundle：142 MiB
- `.app` bundle：143 MiB
- 构建和验证退出码：0

## 冻结包验证

验证脚本在隔离的临时 HOME 与 `DEBRIEF_DATA_DIR` 中直接启动冻结可执行文件，并通过：

1. 原生凭证存储启动探针。
2. 练习沙箱契约流程。
3. 课程闯关状态与恢复流程。
4. 五个核心产品栏目流程。
5. 本地 loopback 模型、SSE、评分、重试与重启证据流程。

最终输出：

```text
cross-platform bundle smoke passed: /private/tmp/debrief-public-final2-export.AhahLP/dist/debrief/debrief
```

## 结论

公开源码不只是能够通过测试；它能在无内部仓库文件、无继承 Git 历史、无开发目录模块路径的
条件下独立安装、构建并运行核心产品流程。macOS arm64 本地技术交付链成立。

## 尚未覆盖

- 本轮桌面处于锁屏状态，因此没有把该临时构建包作为新的真人 AX 点击证据；冻结包的主流程由
  随仓脚本直接驱动并验证。
- Windows 和 Linux 仍需 GitHub hosted runner 产生原生构建证据。
- 正式发布仍需项目所有者选择 SPDX `LICENSE`。
- macOS 对外分发仍需 Developer ID 签名和 Apple 公证。
