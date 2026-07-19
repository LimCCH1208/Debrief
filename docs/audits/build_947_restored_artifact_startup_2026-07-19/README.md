# Build 947 归档恢复后启动门禁

## 缺口

Build 945 已验证三平台 QA 归档能够恢复主程序、练习 worker、POSIX 可执行位和符号链接。
但“文件结构恢复完整”仍不能证明动态库路径、Qt bundle 查找和冻结应用启动链路可用。

## 修复

`scripts/package_cross_platform_qa.py` 现在会在上传前：

1. 创建平台原生归档；
2. 解包到全新的临时目录；
3. 核对主程序、worker、权限和链接；
4. 使用隔离的 HOME、应用数据目录和平台配置启动恢复后的主程序；
5. 要求冻结应用在 30 秒内完成受控启动并以退出码 0 结束；
6. 只有全部通过才生成 SHA-256、JSON 报告并交给 artifact 上传步骤。

恢复后启动不会读取开发机正式数据库或钥匙串，也不会发起真实供应商请求。

## 干净公开仓库验证

从提交 `88fd0be22bf4a3bcf3a2e2019372c6de7b0c3133` 导出独立公开仓库：

- 公开根提交：`a9349c5850cd50eade8b2161d0e724f8f5ac18f0`
- frozen sync：77 个包
- 三平台矩阵同款测试：`723 passed in 40.12s`
- 主仓库完整测试：`772 passed in 21.42s`
- PyInstaller macOS arm64 构建：通过
- 原始冻结包课程、五栏目、沙箱和本地模型流程：通过
- `.app` 归档恢复：通过
- 恢复后的 `.app` 主程序实际启动：通过
- 恢复符号链接：123
- QA ZIP：70,546,990 bytes
- SHA-256：`fc5efeba72f996aa9d75b7ba513a5efc51ddbff96bdf3757be2d79243c31c063`
- 公开 Git 工作树：洁净

## 边界

Windows 和 Linux 的恢复后启动逻辑使用同一平台无关环境契约，并由单元测试验证隔离状态；
对应系统的真实 PyInstaller 可执行文件仍须在 GitHub hosted runner 上产生和启动。正式发布的
remote、SPDX `LICENSE`、Developer ID 与 Apple 公证条件没有被本机验证替代。
