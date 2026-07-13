# debrief

debrief 是给 0 基础 AI 开发者用的项目记忆与代码复盘客户端。它读取用户已经用 AI Agent 写出来的项目，把本地代码、Agent 轨迹和知识盲区整理成可追溯的项目记忆、代码证据与复盘路线。

## 当前状态

- 源码已从本机 Claude Code 历史与 file-history 备份恢复到 git 仓库。
- 技术栈是 Python 3.11 + PySide6 + SQLite + LiteLLM + PyInstaller。
- macOS 打包后的数据目录是 `~/Library/Application Support/debrief`。
- 真实 `config.json` 不进仓库；请从 `config.example.json` 复制后本地填写。

旧版数据库首次升级前会在同目录保留 `debrief.db.pre-v3.bak`。迁移使用
SQLite 事务，任一步失败都会回滚并停止启动，不会带着半迁移的数据继续进入课程；
macOS/Linux 下应用数据目录权限为 `0700`，主数据库、配置回退和迁移备份均为
`0600`。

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

## 选择复盘模型

设置页里的“选择大模型”支持以下连接方式：

- OpenAI、Claude、Gemini、DeepSeek 官方 API：按官方鉴权协议实时读取当前账号可用模型。
- OpenAI 兼容中转站：根据自定义 `API Base` 调用 `/models`，并通过中转站执行复盘请求。
- 未开放模型列表的中转站：保留手动模型名称入口。

选择结果会写入本机 `config.json`，并立即更新当前会话的 LiteLLM 路由。macOS/Linux 下该文件权限会收紧为仅当前用户可读写。

## macOS 打包

```bash
scripts/build-mac.sh
```

产物：

- `dist/debrief/debrief`：onedir 内的可执行文件
- `dist/debrief.app`：macOS App bundle

开发构建是 Apple Silicon `arm64` App，并使用 ad-hoc 签名，只用于本机测试。

生成明确标注为“未公证、仅本机 QA”的版本化 DMG：

```bash
scripts/package-mac-qa.sh
```

该脚本会验证 Bundle ID、版本、构建号、arm64 架构和 ad-hoc 签名，使用
`diskutil` 创建镜像，执行完整性校验，只读挂载后从镜像内部启动一次 App，
最后在 `dist/qa/` 生成 DMG、SHA-256 和 `notarized: false` 清单。该产物不能
替代 Developer ID 签名和 Apple 公证，只用于发布前本机验证。

已经在独立目录完成构建时，可以在不覆盖 `dist/debrief.app` 的情况下复用同一套
QA 门禁：

```bash
DEBRIEF_QA_APP="$PWD/build/qa-dist/debrief.app" \
DEBRIEF_BUILD_NUMBER=123 scripts/package-mac-qa.sh --skip-build
```

## macOS 正式发布

直接分发使用 Developer ID 签名、公证后的 DMG。产品版本只在
`pyproject.toml` 的 `project.version` 维护；`CFBundleVersion` 默认使用 Git
提交计数，也可以通过 `DEBRIEF_BUILD_NUMBER` 显式指定。

先把 Notary 凭据存入 macOS Keychain：

```bash
xcrun notarytool store-credentials debrief-notary
```

预检证书与公证连接：

```bash
DEBRIEF_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
scripts/release-mac.sh --preflight
```

生成正式发布包：

```bash
DEBRIEF_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
DEBRIEF_NOTARY_PROFILE=debrief-notary \
scripts/release-mac.sh
```

脚本会依次执行完整测试、arm64 构建、Hardened Runtime 签名验证、DMG
生成与签名、Apple 公证、ticket staple、Gatekeeper 检查和 SHA-256 输出。
任一门禁失败都不会生成“发布成功”结果。

## 恢复来源

恢复脚本保留在 `tools/`：

- `tools/recover-from-claude-jsonl.mjs`：从 Claude Code JSONL 的 Write/Edit 记录恢复文本源码
- `tools/restore-from-claude-file-history.mjs`：从 Claude file-history snapshot 恢复最终备份文件

默认跳过 `config.json`、`temp/`、构建产物和虚拟环境，避免把密钥或运行缓存放进 git。
