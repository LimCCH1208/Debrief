# Build 857 项目概念账本一致性审计

## 问题

真实 Hermes 项目的代码证据页包含 1005 条证据、800 个不同概念，但概念账本只显示 5 条全局示例掌握记录。根因是概念账本只要发现任意 `user_knowledge` 数据，就会忽略当前项目的 `concept_evidence`。

## 修复

- 新增项目级概念账本查询，以当前项目证据为数据边界，并合并同名概念的全局掌握状态。
- 同一概念的多条证据会去重展示，同时保留证据数量、来源项目和首个精确文件行号。
- 项目上下文存在时不再回退到无关的全局概念；只有没有项目上下文时才展示全局学习账本。
- 将解析器内部的 `async_def` 等分类转成面向初学者的“异步函数”等名称。
- 点击概念的“复盘证据”会打开代码证据页，并定位到该概念对应的真实文件和行号。

## 真实数据验证

- 数据库：真实 Hermes 数据库的隔离副本。
- 当前项目：`hermes-agent-src`（project id 11）。
- 项目证据：1005 条；不同概念：800 个。
- 全局掌握记录：5 条，均未混入 Hermes 项目概念列表。
- SQLite `integrity_check`：`ok`。
- 800 个概念查询：2.59 ms。
- 概念账本直接加载：8.48 ms。
- 从概念账本回到精确代码证据：192.12 ms。
- 精确回跳：`ui-tui/src/lib/memoryMonitor.ts:36`。

## 自动验证

- `python -m compileall -q src tests`
- `QT_QPA_PLATFORM=offscreen python -m pytest tests -q`
- 结果：587 项测试全部通过。

## 效果图

![Hermes 当前项目 800 个概念](01-hermes-800-concepts.png)

![概念回到精确代码证据](02-concept-evidence-return.png)

## 打包验收

- 产物：`dist/qa/debrief-0.1.0-857-arm64-local-qa.dmg`。
- SHA-256：`807b686d42268b5a7770201d2116e078af107fc463be54c0246e9a84a5852a75`。
- 通过 arm64 构建、ad-hoc 签名、DMG CRC、只读镜像启动、复制安装、第二次启动、练习沙箱 smoke 和课程闯关 smoke。
- `/Applications/debrief.app` 已更新为 Build 857；替换前使用 SQLite backup 备份真实数据库，替换后代码签名结构有效。
- 已安装 App 从 Agent 首页进入 Hermes 当前项目，概念账本的原生辅助功能描述报告 800 个项目概念；点击首个概念后定位到 `ui-tui/src/lib/memoryMonitor.ts:36`。

![已安装 Build 857 的 800 个 Hermes 概念](03-installed-hermes-800-concepts.jpg)

![已安装 Build 857 回到第 36 行](04-installed-concept-evidence-return.jpg)
