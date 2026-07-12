# debrief 本地 QA DMG 审计（2026-07-13）

## 产物

- 文件：`dist/qa/debrief-0.1.0-745-arm64-local-qa.dmg`
- 大小：70,303,232 bytes
- 产品版本：0.1.0
- 构建号：745
- Bundle ID：`ai.debrief.app`
- 架构：arm64
- 签名：ad-hoc
- Apple 公证：否
- SHA-256：`8793d2e50710b06f6fbe6a460bc51c692c149ed622f68609ca9f49bfadf33704`

二进制 DMG 位于被 Git 忽略的 `dist/qa/`；仓库保存生成脚本、测试和本审计证据，
避免将大体积构建产物提交到源码历史。

## 已执行验证

1. 重新构建 App，并通过 406 项自动化测试和打包启动冒烟。
2. 校验 `CFBundleIdentifier`、产品版本、构建号和 arm64 架构。
3. 校验 App bundle 的 ad-hoc 签名完整性。
4. 使用当前 macOS 的 `diskutil image create from` 创建压缩 DMG。
5. `hdiutil verify` 完成全部分区和镜像 CRC 校验。
6. 只读、隐藏挂载 DMG，确认 `debrief.app` 与 `LOCAL-QA-ONLY.txt` 存在。
7. 从挂载镜像内部启动 App；隔离数据目录完成初始化，扫描 9 家 Agent / 7 个项目，随后按 smoke timer 正常退出。
8. 卸载镜像并生成 SHA-256 与 `notarized: false` manifest。

## 边界

这是发布链路的本机 QA 产物，不是可公开分发的安装包。正式 DMG 仍必须使用
Developer ID Application 签名，提交 Apple notary service，获得 Accepted 状态，
staple ticket，并通过 Gatekeeper 验收。
