# Build 953 字体回退修复交付验收

## 目标

Build 951 已经交付当前低饱和课程界面，但首次进入代码证据页时，Qt 仍会解析富文本
`<code>` 标签隐式指定的 `Monospace` 家族并输出一次字体别名警告。本轮只修复字体契约与对应
回归门禁，不改变页面结构、配色或交互。

## 根因与修复

- 根因：`ChatPanel.set_current_context()` 将文件路径写进 `<code>`，触发 Qt 的通用
  `Monospace` 家族解析。
- 修复：富文本代码片段和路径统一使用 `theme.FONT_MONO` 的显式字体栈，并在插入 HTML
  前转义用户内容。
- 同类清理：编辑器、课程、练习、概念和知识图谱组件统一通过 `QFont.setFamilies()`
  使用跨平台字体候选，不再使用 `StyleHint.Monospace` 或隐式 `<pre>/<code>` 字体。
- 回归门禁：完整产品流安装 Qt message handler；如再次出现 `Monospace` 或
  `Populating font family aliases`，smoke 直接失败。

## 洁净构建

- 来源提交：`89829516ec6a1009fefa71fc534276682c90f858`
- 构建号：953
- 完整测试：`777 passed in 43.46s`
- 架构：macOS arm64
- 签名：ad-hoc，本地 QA 专用
- QA DMG：`dist/qa/debrief-0.1.0-953-arm64-local-qa.dmg`
- SHA-256：`e23cc9a6995cbea49d31e7c7615419de2b0560179cfd30c1c94deba6c2944812`

## 构建门禁

Build 953 依次通过：

1. 主程序与独立练习 worker 的洁净 PyInstaller 构建。
2. bundle id、版本、arm64、ad-hoc 签名与只读 DMG 校验。
3. 闯关流程、五栏目产品流、练习沙箱和本地模型链路 smoke。
4. 三次隔离安装态启动、覆盖安装及数据库保留。
5. 前台动画空闲功耗：单核 CPU `4.164%`，RSS 增长 `0 MB`。
6. `debrief` 与 `debrief-exercise-worker` 零新增原生崩溃报告。
7. 产品流日志不存在 `Monospace`、`font family aliases` 或字体别名初始化警告。

## 当前安装版

Build 953 已安装到 `/Applications/debrief.app`。Build 951 保留在：

`/Applications/debrief.app.build951-backup-20260719-205146`

安装后直接从 `/Applications` 再次运行闯关、五栏目和练习沙箱 smoke，全部通过；
`codesign --verify --deep --strict` 通过。随后使用真实用户数据目录无交互启动：

- Agent 恢复：9 家 / 10 个项目，`0.122s`。
- SQLite `integrity_check`：`ok`。
- 原生崩溃增量：0。
- 未读取 Keychain；真实配置没有明文 API Key，因此模型任务保持待配置状态。

## 画面

![当前低饱和课程配色](01-current-course-palette.png)

这张图来自同一 UI 状态的离屏渲染。Build 953 的改动只涉及字体解析与回归门禁，因此画面
沿用 Build 951 已验收的石墨黑、银白、低饱和灰绿和极少量暖色提示，不再使用旧截图中
突兀的高饱和蓝色大色块。桌面实体窗口截图与 AX 点击本轮未重新声明为通过。

## 剩余边界

- Build 953 实体 AX 点击与实体窗口截图仍需在可见桌面环境补充。
- Windows/Linux 原生包待 GitHub hosted runner。
- 正式 macOS 分发待 Developer ID 与 Apple 公证。
- 真实供应商计费请求待用户自有 API Key 与预算。
