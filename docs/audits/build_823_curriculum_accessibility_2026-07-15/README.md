# Build 823 课程地图可访问性审计

日期：2026-07-15

## 问题

Build 822 的课程卡片由自绘 `QFrame` 覆盖在空文本 `QListWidgetItem` 上。视觉内容正常，但 macOS Accessibility 树只能看到 23 个没有名称和说明的 `row`。VoiceOver 用户无法判断当前关卡、锁定状态或下一步任务。

## 修复

- 保留现有课程卡片视觉，不新增装饰或布局变化。
- 每个关卡 item 使用 Qt 原生 `AccessibleTextRole` 暴露关卡序号和完整标题。
- 使用 `AccessibleDescriptionRole` 暴露闯关状态、下一步、Part、预计时长、概念数和项目证据数。
- 游戏状态变化时同步刷新 item 的可访问说明，避免屏幕状态与听读状态不一致。
- Part 分段和课程空状态也提供原生名称与说明。

## 真实 Mac 验收

通过 Computer Use 读取打包后的 Build 823 原生 AX 树，不依赖测试替身。

修复前：

```text
row
  text
row
  text
```

修复后：

```text
课程分段 1: Python 入门 — 第 1 部分课程
第 1 关: 程序到底是什么？你的 screen-assistant 本质上也是一串电脑指令
  观察中; 下一步 找到变化位置; P1 · 4分 · 概念3
第 2 关: 变量：给数据贴名字标签 —— 就像给屏幕助手里的窗口取别名
  待解锁; 下一步 完成前一关后解锁; P1 · 5分 · 概念2
第 14 关: 你的 pyproject.toml 项目名片：依赖和元数据是怎么写的
  待解锁; 下一步 完成前一关后解锁; P2 · 7分 · 概念3 · 证据1
```

AX 树确认全部 23 个关卡及 4 个 Part 分段均具有名称和说明。课程主入口、模型缺失恢复页和五路由仍可正常进入，没有出现崩溃。

## 自动化与产物

- 课程视图聚焦测试：22 项通过。
- 完整测试：522 项通过。
- `debrief-0.1.0-823-arm64-local-qa.dmg` 完成 arm64 构建、ad-hoc 签名、CRC、只读挂载、练习沙箱 smoke、复制安装、覆盖重装和数据库哈希保留。
- SHA-256：`e5fe8556adfdfe2bf55eb2f3db14cb4e501d073f91cfff5cb07f1140ccb6bf40`。

## 效果图

![课程闯关视觉基线](01-curriculum-accessibility.jpeg)

截图复用同一视觉实现的既有完整场景渲染。Build 823 外观与 Build 822 保持一致；本轮变化位于系统可访问层，实际验收依据是打包 App 的原生 AX 树。
