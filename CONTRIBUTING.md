# Contributing to debrief

debrief 面向 Windows、macOS 和 Linux。提交代码时，核心教学流程不能依赖某个系统的
私有路径、字体或 shell；平台能力应当显式检测，并在不可用时失败关闭。

## 本地开发

需要 Python 3.11 和 [uv](https://docs.astral.sh/uv/)。

```bash
uv sync --frozen --group dev
uv run debrief
```

也可以直接运行源码入口：

```bash
uv run python main.py
```

应用数据默认写入各系统的用户数据目录：

| 系统 | 默认目录 |
| --- | --- |
| Windows | `%APPDATA%\debrief` |
| macOS | `~/Library/Application Support/debrief` |
| Linux | `$XDG_DATA_HOME/debrief`，未设置时为 `~/.local/share/debrief` |

测试或开发时可设置 `DEBRIEF_DATA_DIR`，避免读取真实项目与真实配置。

## 验证

```bash
uv run pytest tests -q
uv run pyinstaller installer/debrief.spec --noconfirm --clean
uv run python scripts/verify-cross-platform-bundle.py
```

GitHub Actions 会在 Windows、macOS 和 Ubuntu 上运行核心测试、构建 unsigned QA 包，
再从冻结产物内部跑课程闯关、产品主流程和本地模型全链路。该模型门禁会真实经过模型
发现、SSE、判题失败重试、修复题、进度保存与重启恢复，但只连接 CI 自己启动的回环
服务，不上传项目代码。macOS 另有原生崩溃、签名和 DMG 门禁。

练习代码在 macOS 使用 Seatbelt、在 Linux 使用 Bubblewrap、在冻结 Windows 包使用
AppContainer。Windows 源码开发模式会失败关闭，不会为了“能运行”而退化为仅依赖
AST 黑名单的伪沙箱。三端冻结包都必须通过正常代码、越界文件和本机网络拒绝探针；
Linux 开发机与构建机需预先安装 `bubblewrap`。

## 提交约束

- 不提交 API Key、真实 `config.json`、Agent 原始会话、用户项目或数据库。
- UI 改动同时提供离屏渲染和真实平台截图，核心按钮必须可点击。
- 平台分支要有对应测试；没有真实平台证据时，不声称该平台已经正式发布。
- 保持课程优先：先展示完整课程地图，再进入单关教学与练习反馈。
