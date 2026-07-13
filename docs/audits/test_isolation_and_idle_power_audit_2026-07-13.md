# debrief 测试隔离与空闲功耗审计（2026-07-13）

## 结论

测试环境现在默认使用独立的临时 HOME、应用数据目录和空凭据环境，不再读取或写入
开发机上的真实 debrief 课程、项目数据库与模型密钥。全窗环境动态刷新频率降低，并
在应用进入后台时停止，保留前台的克制动态，同时减少持续空闲消耗。

## 测试数据边界

打包回归曾暴露一个真实问题：pytest 没有统一隔离 HOME 和 `DEBRIEF_DATA_DIR`，部分
课程测试把 `curriculum_1.json`、`curriculum_42.json`、`curriculum_43.json` 和
`curriculum_45.json` 写进了用户的 `~/Library/Application Support/debrief/curriculum`。
这些文件被保留，没有用自动清理掩盖问题。

根因修复位于 `tests/conftest.py`：每个测试自动获得独立临时 HOME 和数据目录，同时
清除 Keychain 开关以及 OpenAI、Anthropic、DeepSeek、Gemini 等模型密钥环境变量。
修复后完整 466 项测试通过；真实课程文件的修改时间在测试前后均为 `1783934706`，
证明回归没有继续写入真实用户状态。

soak 的控件增长统计也改为只观察本轮 MainWindow 的对象树，不再把同一 pytest 进程中
其他测试尚待回收的 Qt 控件误算为 debrief 泄漏。

## 动态功耗边界

`_AppShellRoot` 原先每 340 ms 重绘整个窗口背景。现在调整为每 800 ms，并监听 Qt
应用活动状态：窗口不可见、系统开启减少动态或应用退到后台时，环境动画定时器停止。

同一份真实项目数据的隔离副本、同一台 Apple Silicon Mac、同一 10 秒离屏启动条件：

| 构建 | 模式 | CPU 时间 / 实时时间 | 单核等效占用 |
| --- | --- | --- | --- |
| 766 修改前 | 默认动态 | 2.01 s / 10.67 s | 18.8% |
| 性能修复构建 | 默认动态 | 1.74 s / 11.35 s | 15.3% |
| 性能修复构建 | 减少动态 | 1.40 s / 11.00 s | 12.7% |

离屏平台不能代表前台真实绘制帧率，上表只用于同机同条件相对比较；它证明降低刷新频率
有效，但不把结果表述成整机功耗。后台停表逻辑另有应用状态回归测试。

## 验证

- `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`：466 passed。
- 主窗口、生命周期与 worker 定向回归：26 passed。
- 性能复测使用独立 arm64 PyInstaller App 和真实数据库的 SQLite 备份副本。
- 打包 App 恢复真实 `screen-assistant` 课程、扫描 9 家 Agent / 8 个项目并正常退出。
