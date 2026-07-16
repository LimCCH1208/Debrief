# Build 861 正式发布追溯清单审计

## 缺口

Build 860 已能验证最终 stapled DMG 和其中的真实 App，但正式产物仍只有 DMG、SHA 文件和 Apple 原始日志。版本、Git commit、签名 Team、公证 submission 与最终 smoke 状态没有被绑定到同一份机器可读记录，后续追溯仍依赖人工拼接多个文件。

## 实现

- 新增 `scripts/write-macos-release-manifest.py`，从最终 DMG 直接计算 SHA-256，原子写入 JSON。
- manifest 记录 schema、产品、直连发布通道、DMG 文件名、版本、Build、arm64、bundle id、Git commit、Developer ID Team、公证 submission 和最终验证状态。
- `scripts/release-mac.sh` 只有在最终 DMG 内 App 的版本、Build、`ai.debrief.app`、arm64、签名、Gatekeeper、练习沙箱和课程闯关全部通过后才生成 manifest。
- manifest 只接受 `Accepted` 公证状态以及非空 Team ID 和 submission ID。
- `.github/workflows/macos-release.yml` 将 manifest 设为必需产物；缺失时 workflow 失败，并与 DMG、checksum 和 Apple 日志一起上传。

## 验证

- 正式发布专项：`23 passed`。
- 全量测试：`594 passed`。
- shell 语法与 Python compileall：通过。
- QA DMG：`dist/qa/debrief-0.1.0-861-arm64-local-qa.dmg`。
- SHA-256：`f33e72f2509f701c04995e60d68c0c3501737d0a3c16b4191e263a546332982b`。
- arm64、ad-hoc 签名、DMG CRC、镜像内启动、复制安装、覆盖重装、数据库保留、练习沙箱和课程闯关均通过。
- `/Applications/debrief.app` 已更新为 Build 861；替换前两个真实数据库已做 SQLite backup，替换前后 `integrity_check=ok`。

## 边界

当前机器仍无 Developer ID Application 身份、Notary profile 和 Git remote，因此没有生成或声称拥有真实签名发布 manifest。只有真实 Apple 公证完整通过后，正式脚本才会产出 `notarized: Accepted` 的追溯清单。

## 界面证据

本轮未修改 UI。macOS 锁屏阻止了安装版前台截图，未将其误报为实机 GUI 验收；下图由同一 Build 861 源码的确定性 Qt 渲染器单独生成，用于确认 Agent 首页没有视觉漂移。

![Build 861 Agent 首页](01-agent-entry-ui-unchanged.png)
