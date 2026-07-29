# debrief

debrief 是面向 0 基础 AI 开发者的代码复盘教学工具，仓库按公开开源协作准备。它读取用户已经用 AI
Agent 写出来的项目，把本地代码、Agent 轨迹和知识盲区整理成可追溯的项目记忆、
代码证据与闯关式课程。

项目以 Python、PySide6 和 SQLite 构建，目标运行平台是 Windows、macOS 和 Linux。
macOS 是当前真实 GUI 验收环境，但不是产品边界。

贡献规范见 [CONTRIBUTING.md](CONTRIBUTING.md)，安全边界见
[SECURITY.md](SECURITY.md)。第三方图标不自动继承未来的代码许可证，详见
[THIRD_PARTY_ASSETS.md](THIRD_PARTY_ASSETS.md)。

## 当前状态

- 源码已从本机 Claude Code 历史与 file-history 备份恢复到 git 仓库。
- 技术栈是 Python 3.11 + PySide6 + SQLite + LiteLLM + PyInstaller。
- `uv.lock` 是三平台通用依赖锁，不再限定 `darwin + arm64`。
- 仓库已准备 Windows、macOS、Ubuntu 的 GitHub Actions workflow；当前本地仓库没有
  remote，因此尚无托管 CI 实际运行证据，不能把 workflow 文件视为绿色构建。
- 真实 `config.json` 不进仓库；优先在 App 的“选择大模型”页面连接，或从
  `config.example.json` 复制后本地填写。
- 当前尚未选定源码许可证，因此还不能把整个仓库描述成已经可自由重分发。Agent
  品牌图标不进入源码或安装包：debrief 只读取本机已安装应用的图标，找不到时使用
  自有像素标题，详见 [THIRD_PARTY_ASSETS.md](THIRD_PARTY_ASSETS.md)。

旧版数据库首次升级前会在同目录保留 `debrief.db.pre-v3.bak`。迁移使用
SQLite 事务，任一步失败都会回滚并停止启动，不会带着半迁移的数据继续进入课程；
macOS/Linux 下应用数据目录权限为 `0700`，主数据库、配置回退和迁移备份均为
`0600`。

## 平台支持

| 能力 | Windows | macOS | Linux |
| --- | --- | --- | --- |
| 源码启动与课程 UI | 目标支持 | 已真实验收 | 目标支持 |
| Agent 项目发现 | 支持常见用户目录与本地轨迹 | 已真实验收 | 支持常见用户目录与本地轨迹 |
| 模型 API Key | Windows 凭据管理器 | macOS 钥匙串 | Secret Service 密钥环 |
| PyInstaller unsigned QA 包 | workflow 已配置，待托管验收 | CI 定义 + 本机打包已验收 | workflow 已配置，待托管验收 |
| 学员代码安全执行 | AppContainer 已实现，待 Windows 实机验收 | Seatbelt 已真实验收 | Bubblewrap 已实现，待 Linux 实机验收 |

“目标支持”表示已经进入三平台 CI 门禁，但在对应 GitHub runner 首次产生绿色证据前，
不把它写成正式发布。Linux 练习使用 Bubblewrap 的空挂载视图、独立网络和进程命名
空间；未安装 `bwrap` 时明确失败关闭。Windows 冻结包把自包含练习 worker 放入
无网络 capability 的 AppContainer 私有目录，并以安全代码、越界文件读取和本机网络
拒绝探针作为发布门禁；源码开发模式不会绕过该边界直接执行学员代码。

## 开发环境

```bash
uv sync --frozen --group dev
uv run pytest tests -q
```

Ubuntu/Debian 开发机还需安装 Linux 练习沙箱：

```bash
sudo apt-get install bubblewrap
```

`pyproject.toml` 定义运行时和开发依赖，`uv.lock` 固定完整解析结果。开发、CI 和
Mac 发布脚本都使用 frozen sync；升级依赖时必须显式运行 `uv lock --upgrade`，并随
代码一起提交新的 lockfile。CI 使用生成当前锁文件的 `uv 0.11.24`。

启动开发版：

```bash
uv run debrief
```

也可以运行 `uv run python main.py`。更多平台说明见
[CONTRIBUTING.md](CONTRIBUTING.md)。

指定独立数据目录：

```bash
DEBRIEF_DATA_DIR=/tmp/debrief-dev uv run debrief
```

## 选择复盘模型

设置页里的“选择大模型”支持以下连接方式：

- OpenAI、Claude、Gemini、DeepSeek 官方 API：按官方鉴权协议实时读取当前账号可用模型。
- OpenAI 兼容中转站：根据自定义 `API Base` 调用 `/models`，并通过中转站执行复盘请求。
- 未开放模型列表的中转站：保留手动模型名称入口。

模型名称、API Base 和生成参数会写入本机 `config.json`，并立即更新当前会话的
LiteLLM 路由。源码启动与打包版的 API Key 都分别进入 Windows 凭据管理器、macOS
钥匙串或 Linux Secret Service，不写入 `config.json`；安全存储不可用或写入失败时，
密钥只保留在当前会话。macOS/Linux 下配置文件权限会收紧为仅当前用户可读写。

模型服务是明确的远程数据边界。用户必须在模型选择页确认当前服务地址后，debrief
才会向该地址发送课程所需的项目文件树、代码片段、Agent 对话片段、练习回答和运行
证据；切换服务地址会自动撤销原确认。所有模型请求经过同一脱敏入口，自动遮盖常见
API Key、Bearer token、私钥、口令和用户主目录名称。自动脱敏是降低误传风险的兜底，
不能替代对中转站运营方与模型服务隐私条款的判断，也不保证识别业务代码中的所有秘密。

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
并在所有冻结 App、挂载镜像和重装检查结束后确认 macOS 没有新增原生
`.ips/.crash` 报告。最后在 `dist/qa/` 生成 DMG、SHA-256、崩溃门禁 JSON 和
`notarized: false` 清单。该产物不能替代 Developer ID 签名和 Apple 公证，只用于
发布前本机验证。

工作区包含尚未提交的设计稿或审计资料时，不需要移动或清理它们。以下入口会从指定
Git 提交建立临时 detached worktree，在其中创建独立冻结环境并执行同一套 QA 门禁，
最后只把完整产物和机器可读证据原子复制回 `dist/qa/`：

```bash
scripts/build-clean-mac-artifact.sh qa HEAD
```

取得 Developer ID 与公证凭据后，同一入口可把正式签名发布链路放进干净 worktree，
并将 DMG、校验和、发布清单、公证响应和原生崩溃报告复制到 `dist/releases/`：

```bash
scripts/build-clean-mac-artifact.sh release HEAD
```

两个命令都只构建已提交的精确 Git revision；当前工作区的未提交内容不会混入产物。

已经在独立目录完成构建时，可以在不覆盖 `dist/debrief.app` 的情况下复用同一套
QA 门禁。脚本直接读取 App 内的构建号，不需要额外设置临时环境变量：

```bash
scripts/package-mac-qa.sh --skip-build "$PWD/build/qa-dist/debrief.app"
```

验证已安装 App 能否安全恢复当前用户状态时，先关闭正在运行的 debrief，再显式提供
数据目录和预期构建号。该门禁以 immutable 模式只读源数据库，把完整状态复制到私有临时目录，在系统层
禁止网络并禁用钥匙串，然后比较运行前后数据库指纹、检查残留进程和原生崩溃报告：

```bash
.venv/bin/python scripts/audit_real_state_compatibility.py \
  --source-data-dir "$HOME/Library/Application Support/debrief" \
  --app /Applications/debrief.app \
  --output-dir "$PWD/build/real-state-audit" \
  --expected-build "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' \
    /Applications/debrief.app/Contents/Info.plist)"
```

审计输出只包含表计数、数据库大小、完整性结果和逻辑哈希，不记录项目名、源码、Agent
消息或数据库行。临时副本会在结束时自动清理；发现外跳符号链接、网络隔离不可用、源
数据库发生变化、App 崩溃或退出残留时，命令会失败关闭。

## 权限与自动化边界

日常开发、测试、离屏 UI 验证和本地 QA 打包默认只读写本仓库与 `/tmp`，不需要
打开 Finder、控制其他 App、扫描受保护目录或关闭宿主沙箱。`package-mac-qa.sh`
把构建、签名校验、只读挂载、启动冒烟和校验和收敛为一个固定入口，避免每次版本
变化都产生新的命令授权。

以下边界不能由项目脚本或 Codex 自行批准：Developer ID 与 Apple 公证凭据、用户
提供的真实模型密钥和计费请求、工作区外受保护数据、GUI 辅助控制，以及破坏性 Git
或进程操作。遇到这些边界时必须明确说明原因；权限失败不能被当成验证通过。完整
审计见 `docs/audits/permission_and_sandbox_audit_2026-07-13.md`。

## 持续集成

`.github/workflows/cross-platform-ci.yml` 配置为在 Windows 2025、macOS 15 和 Ubuntu
24.04 上使用同一份 frozen lock；当前尚无 remote，因此以下是 workflow 的门禁设计，
不是已取得的托管运行结果。三平台矩阵启动前，独立的 public-source job 会先拒绝密钥、
用户数据库、开发者绝对路径、未审查品牌素材和超过 GitHub 单文件上限的文件，并产出
机器可读报告。随后矩阵运行核心测试、构建 PyInstaller onedir 包，再从冻结产物内部
跑沙箱边界、课程闯关与产品主流程，并使用仅监听回环地址的确定性模型服务验证模型
发现、SSE 生成、判题重试、修复题、进度持久化和进程重启恢复。三个 unsigned QA 包
会作为流水线 artifact 保留 14 天。

当前私有工程仓库保留完整视觉审计历史；公开源码快照会按 `public-source.toml` 排除
`docs/audits/`、`docs/design/` 和 `tools/test_reports/`。选择许可证后可直接生成一个
独立、已提交的 Git 仓库：

```bash
python scripts/check_public_source.py --output build/public-source-report.json
python scripts/export_public_repository.py /tmp/debrief-public
```

在尚未选择许可证、但需要验证最新提交能否独立恢复时，可生成明确标记为
`publish_ready: false` 的内部 QA 交付。该命令从指定提交创建隔离 worktree，在导出的
公开仓库内完成冻结依赖、完整测试、宿主平台 PyInstaller 与产品主流程验证，并生成
可自克隆校验的 Git bundle、源码 tar 和宿主平台 unsigned QA 包：

```bash
python scripts/build_public_source_qa.py HEAD
```

产物位于 `dist/public-source-qa/build-<number>/`。该 QA 入口不能替代 SPDX 许可证决定，
也不会把缺少许可证的快照标记为可公开发布。

许可证尚未选择时，只能用 `--allow-missing-license` 生成内部 QA 快照，报告会保持
`publish_ready: false`，不会把它误写成可公开发布。

选择许可证并推送到 GitHub 后，手动运行 `Public source release` workflow。它不会
接受缺少许可证或带有未提交公开文件的快照；通过后会同时产出可直接审阅的源码
`tar.gz`、保留独立提交历史的 Git bundle、公开源码清单和 `SHA256SUMS`。日常
`Cross-platform CI` 仍使用 `--allow-missing-license`，只代表技术 QA 通过，不代表
已经取得公开发布所需的法律授权。

`.github/workflows/macos-ci.yml` 会在 Pull Request、`main` 分支提交和手动触发时，
使用 GitHub 的 `macos-15` arm64 runner 执行完整测试并构建 App。流水线会在安装依赖前
确认宿主为原生 Apple Silicon 且没有运行在 Rosetta，再复核产品版本、单调构建号、
Mach-O 架构和 bundle 签名，最后上传保留 14 天的本地 QA App 压缩包。
CI 还会从流水线开始时建立 DiagnosticReports 基线，任何新增 `debrief` 原生崩溃
都会让任务失败并留下机器可读报告。CI 不读取 Developer ID、Notary profile 或模型
API Key，上传产物仍是 ad-hoc QA 构建，不能作为公开发行包。

## macOS 正式发布

直接分发使用 Developer ID 签名、公证后的 DMG。产品版本只在
`pyproject.toml` 的 `project.version` 维护；`CFBundleVersion` 默认取 Git 提交计数与
`installer/macos-build-number.txt` 已交付基线中的较大值。可以通过
`DEBRIEF_BUILD_NUMBER` 显式指定更高版本，但低于已交付基线的值会失败关闭。

先把 Notary 凭据存入 macOS Keychain：

```bash
xcrun notarytool store-credentials debrief-notary
```

一次性预检本机架构、构建号、Git 状态、证书、公证连接和 GitHub 托管发布条件：

```bash
DEBRIEF_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
scripts/release-mac.sh --preflight
```

如果从不包含 `.venv` 的干净 release worktree 运行预检，可以显式复用工程的
Python 3.11+ 解释器，避免退回过旧的系统 Python：

```bash
DEBRIEF_READINESS_PYTHON="/path/to/debrief/.venv/bin/python" \
DEBRIEF_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)" \
scripts/release-mac.sh --preflight
```

预检会把全部结果写入 `build/macos-release-readiness.json`，并分别报告本机构建、
本机正式签名发布和 GitHub 托管发布是否就绪；缺少多个条件时会一次列全，不会在
第一项失败后停止。报告只记录检查状态和修复动作，不记录证书内容或公证凭据。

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

恢复脚本保留在 `tools/`，但不再写死任何开发者用户名或磁盘路径。使用时必须显式提供
原项目路径和本机 Claude 数据位置，避免误扫其他项目：

- `tools/recover-from-claude-jsonl.mjs`：从 Claude Code JSONL 的 Write/Edit 记录恢复文本源码
- `tools/restore-from-claude-file-history.mjs`：从 Claude file-history snapshot 恢复最终备份文件

```bash
DEBRIEF_RECOVERY_PROJECT_ROOT='C:\Users\name\debrief' \
node tools/recover-from-claude-jsonl.mjs ~/.claude/projects/<project-key>

node tools/restore-from-claude-file-history.mjs \
  'C:\Users\name\debrief' \
  ~/.claude/projects/<project-key>/<session-id>.jsonl \
  ~/.claude/file-history/<session-id>
```

默认跳过 `config.json`、`temp/`、构建产物和虚拟环境，避免把密钥或运行缓存放进 git。
