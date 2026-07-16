# Build 860 正式分发物门禁审计

## 发现的问题

正式发布脚本此前会确认 DMG 公证状态为 `Accepted`、公证日志没有 issue，并对 DMG 执行 staple 和 Gatekeeper 检查；但它没有确认 `ticketContents` 实际覆盖 `debrief.app`，也没有重新挂载最终 stapled DMG 检查用户真正拿到的那份 App。

这会留下一个发布盲区：源 App 通过检查，不等于最终镜像中的 App 版本、架构、签名和课程运行门禁仍然一致。

## 修复

- 新增结构化 JSON 校验器 `scripts/verify-macos-notary-log.py`。
- 公证日志必须为 `Accepted`、没有 issue、有 ticket contents，并明确包含 `debrief.app` 路径，否则发布立即失败。
- staple 后只读挂载最终 DMG，确认没有本地 QA 标记，再把镜像内 App 提取到独立验证目录。
- 对提取出的 App 重新检查版本、Build 号、arm64 架构、严格代码签名与 Gatekeeper。
- 对最终分发 App 再跑练习沙箱和课程闯关 smoke；挂载或验证中途失败也会自动卸载镜像。

该顺序符合 Apple 的公证说明：自动化流程应检查完整公证日志，并对最终分发物附加和验证票据。参考 [Notarizing macOS software before distribution](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) 与 [Customizing the notarization workflow](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow)。

## 验证

- 发布契约测试：`21 passed`。
- 全量测试：`592 passed`。
- `bash -n scripts/release-mac.sh scripts/package-mac-qa.sh`：通过。
- 无 Developer ID 的预检按预期失败，不会生成伪正式包。
- QA DMG：`dist/qa/debrief-0.1.0-860-arm64-local-qa.dmg`。
- SHA-256：`2798ac4dd68a74e9c4d46af1f3f7995f28609ba9b7cfb48e7652ba292beaa34b`。
- arm64 构建、DMG CRC、镜像内启动、复制安装、覆盖重装、练习沙箱、课程闯关和数据库保留全部通过。
- `/Applications/debrief.app` 已替换为 Build 860；替换前两个真实数据库均为 `integrity_check=ok` 并已做 SQLite backup，替换后仍为 `ok`。

## 外部边界

当前机器没有 Developer ID Application 身份与可用 Notary profile，仓库也没有 Git remote。因此本轮验证了正式发布代码会正确失败和完整检查，但没有声称已经取得 Apple 的真实公证票据。

## 界面回归

本轮没有修改 UI。下图是 Build 860 源码重新渲染的 Agent 选择首页，用于确认发布改动没有造成界面漂移。

![Build 860 Agent 选择首页](01-agent-entry-ui-unchanged.png)
