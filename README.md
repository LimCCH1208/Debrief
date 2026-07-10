# debrief

debrief 是给 0 基础 AI 开发者用的项目记忆与代码复盘客户端。它读取用户已经用 AI Agent 写出来的项目，把本地代码、Agent 轨迹和知识盲区整理成可追溯的项目记忆、代码证据与复盘路线。

## 当前状态

- 源码已从本机 Claude Code 历史与 file-history 备份恢复到 git 仓库。
- 技术栈是 Python 3.11 + PySide6 + SQLite + LiteLLM + PyInstaller。
- macOS 打包后的数据目录是 `~/Library/Application Support/debrief`。
- 真实 `config.json` 不进仓库；请从 `config.example.json` 复制后本地填写。

## 开发环境

```bash
uv venv --python /Users/a1-6/.local/bin/python3.11 .venv
uv pip install -e . pytest pyinstaller
.venv/bin/python -m pytest tests -q
```

启动开发版：

```bash
.venv/bin/python main.py
```

指定独立数据目录：

```bash
DEBRIEF_DATA_DIR=/tmp/debrief-dev .venv/bin/python main.py
```

## macOS 打包

```bash
scripts/build-mac.sh
```

产物：

- `dist/debrief/debrief`：onedir 内的可执行文件
- `dist/debrief.app`：macOS App bundle

## 恢复来源

恢复脚本保留在 `tools/`：

- `tools/recover-from-claude-jsonl.mjs`：从 Claude Code JSONL 的 Write/Edit 记录恢复文本源码
- `tools/restore-from-claude-file-history.mjs`：从 Claude file-history snapshot 恢复最终备份文件

默认跳过 `config.json`、`temp/`、构建产物和虚拟环境，避免把密钥或运行缓存放进 git。
