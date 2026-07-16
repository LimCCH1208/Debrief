# Build 880 双进程原生崩溃门禁

## 复现缺口

macOS 包同时发布 `debrief` 主程序和 `debrief-exercise-worker` 隔离练习进程。
旧门禁只声明 `debrief`，依赖文件名前缀顺带匹配练习进程：它可能抓到报告，但输出
无法证明两个进程都在发布范围内，正式清单也不会拒绝缺少练习进程覆盖的报告。

## 实现

- 原生崩溃检查器支持重复 `--process`，报告升级到 schema 2，并保存完整进程列表。
- 每条 `.ips` / `.crash` 记录写入实际命中的进程；现代 `.ips` 优先使用
  `app_name` / `procName` 元数据，文件名前缀只作为回退。
- 本机构建、QA DMG、GitHub arm64 CI 和正式签名公证脚本全部显式检查主程序与练习
  进程。
- QA 清单保存 `native_crash_processes`；正式发布清单缺少任一进程时拒绝生成。

## 验证

- 崩溃、打包和发布专项：`35 passed`。
- 全量测试：`623 passed`。
- 人为注入 `debrief-exercise-worker` Build 880 崩溃报告后，门禁以退出码 `1`
  失败，并将命中进程写为 `debrief-exercise-worker`。
- QA DMG：`dist/qa/debrief-0.1.0-880-arm64-local-qa.dmg`。
- SHA-256：`ceccf5285c2e2075f5116b28b4a56dee4a1cef6789f0d2f1d76e559aaae378ce`。
- QA DMG 与 `/Applications/debrief.app` 均通过普通启动、练习沙箱、课程闯关、
  五页面产品链路、实时模型链路和双进程零新增原生崩溃门禁。
- Build 879 备份保存在
  `build/install-backups/debrief-build879-pre880-20260717-050613.app`。

## 证据

- [当前主页无视觉回归](01-homepage-unchanged.png)
- [QA 双进程崩溃报告](qa-native-crash-gate.json)
- [安装态双进程崩溃报告](installed-native-crash-gate.json)
- [人为注入练习进程崩溃](simulated-worker-crash-gate.json)
- [人为注入失败输出](simulated-worker-crash-gate.txt)
- [QA 产物清单](qa-manifest.json)

## 外部边界

本轮证明了仓库内、QA 和安装态的双进程门禁。正式 Developer ID 签名与 Apple
公证仍需要外部证书和 Notary 凭据；当前仓库没有 Git remote，因此 GitHub-hosted
workflow 仍只能由后续远端验收。
