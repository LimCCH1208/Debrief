# Build 916 课程代码证据实机验收

## 结论

Build 916 修复了旧课程缓存中 `user_code_refs` 为空的问题。已经生成的课程进度会保留，并在打开课程地图时补绑定当前项目内仍然存在的真实文件和行号；无法验证的文件不会被伪装成项目证据。

## 根因

真实项目 `debrief` 的课程缓存已经包含 5 个关卡，但所有关卡的 `user_code_refs` 都为空。界面因此只能显示“当前项目”等泛化占位文案，故事开场还会错误暗示已经找到真实项目线索。

## 修复后的证据映射

| 关卡 | 代码证据 |
| --- | --- |
| 程序从哪里开始运行 | `main.py:14` |
| 变量如何保存项目状态 | `main.py:8` |
| 函数如何串起一次任务 | `main.py:15` |
| 异步任务为什么需要等待 | `src/debrief/app/workers.py:95` |
| 从入口复盘完整执行路线 | `main.py:14` |

绑定器只接受位于当前项目目录内、仍然存在且通过项目文件安全校验的文件。Python 入口、赋值与调用位置通过 AST 定位；异步等语义证据从已经索引并验证过的概念行中选择。验证过的结果会写回课程缓存，避免每次打开重复修复。

## 真实 Mac 操作验收

1. 从 `/Applications/debrief.app` 启动 Build 916。
2. 首页保留 Agent 来源入口，选择 `Codex`。
3. 选择“AI项目记忆与复盘客户端”，进入 `debrief` 课程地图。
4. 5 个关卡均显示 `证据1`，下一关卡显示 `1 EVIDENCE`。
5. 进入第 1 关，故事开场显示线索位于 `main.py`。
6. 课程页显示 `入口线索 main.py` 和 `main.py L14` 证据卡。
7. 点击证据卡后进入代码证据页，定位并选中 `main.py:14`，右侧显示“复盘第 14 行”。

## 自动验证

- 全量测试：`689 passed in 19.85s`
- 相关回归测试：`61 passed in 0.30s`
- 产品流程、课程闯关、模型转发与注入式 503 故障恢复 smoke：通过
- 安装覆盖：3 次启动，用户数据和数据库保持完整
- 原生崩溃门禁：`debrief` 与 `debrief-exercise-worker` 均无新增 macOS crash report
- 安装包签名：ad-hoc 签名通过 `codesign --verify --deep --strict`
- DMG SHA-256：`c23810f7a3adcd3185f09008ea865dbc2e2207e58c3e99c4d2e8123d66aeb06d`

## 功耗门禁

- 单核 CPU：`2.858%`，上限 `8%`
- RSS 峰值：`270.516 MB`，上限 `380 MB`
- RSS 增长：`0.031 MB`，上限 `24 MB`
- 活跃视觉定时器：`3`

## 证据文件

- `09-before-after-evidence-comparison.png`：同一课程页修复前后对比
- `08-after-click-main-py-line-14.png`：点击证据后定位到真实代码行
- `10-package-manifest.json`：最终安装包清单
- `11-package-sha256.txt`：DMG 校验值
- `12-idle-power.json`：功耗门禁原始结果
- `13-native-crash-gate.json`：原生崩溃门禁原始结果

## 尚未覆盖的外部发布条件

- 当前仓库没有配置可验证的远程仓库与托管 CI。
- 本机没有配置 Apple Developer ID 公证凭据，因此本轮是本地 QA DMG，不是公证发布包。
- 真实付费模型的账户额度、限流和长期稳定性仍需在对应供应商账户条件具备后验收。
- VoiceOver 与真实初学者可用性研究仍属于后续外部验收。
