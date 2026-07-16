# Build 854 多语言课程一致性审计

## 目标

Build 853 已能索引主流编程语言，但课程 Prompt、课程分段、例题高亮和本地反馈仍默认使用 Python。本轮把已索引的项目语言贯穿到课程生成与显示，避免 TypeScript、Rust、Go 等项目被错误改写成 Python 教程。

## 实现

- 从代表性代码证据与项目 manifest 推断主语言，不重新扫描大型仓库。
- 将主语言写入课程缓存；Prompt v8 会让旧课程安全重建。
- Python 项目继续使用已经验证的成熟教学契约。
- 非 Python 项目使用独立的 provider-neutral 课程骨架与微课契约，强制绑定真实文件、行号和原语言语法。
- 答错重出、标点反馈、课程分段、关卡标题和 Pygments 例题高亮继承同一语言。
- 独立“练习验证”工具仍明确是 Python Seatbelt 沙箱；本轮不在用户电脑上执行未经审计的 Node、Rust、Go 等运行时。

## 验证

- 全量测试：`578 passed`，包含 Python v7 课程保留和非 Python v7 课程重建的迁移回归。
- TypeScript 课程生成测试确认 Prompt 禁止 Python 偷渡，缓存重启后仍保留 `TypeScript`。
- Rust manifest 回退、TypeScript/JavaScript 混合项目优先级、语言化错题与代码高亮均有自动化覆盖。
- Qt 离屏渲染完成：
  - `01f-curriculum-typescript.png`
  - `02n-lesson-typescript.png`
- Mac QA：`debrief-0.1.0-854-arm64-local-qa.dmg` 已通过 arm64、ad-hoc 签名、只读镜像启动、练习沙箱、离线闯关、两次覆盖安装和数据库保留门禁。
- SHA-256：`a21d8df63a05eae842a9f2c0e06d0513465b437624747a836d51c963d1ee101a`。
- `/Applications/debrief.app` 已安装 Build 854，并在隔离数据目录完成启动与正常退出。

## 结果

代码证据、课程路线、关卡练习和显示语言现在属于同一条状态链。非 Python 项目不再得到 Python 入门分段或 Python 示例代码，同时没有扩大本地代码执行权限。

旧版课程采用差异化迁移：Python v7 课程会保留关卡、答案和完成状态，只补语言元数据；非 Python v7 课程才重新生成，以清除旧 Python 模板造成的内容污染。
