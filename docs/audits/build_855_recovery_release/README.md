# Build 855 恢复与发布门禁审计

本轮不改变 Agent 首页或课程闯关的视觉主框架，修复两条会让学习者误以为系统仍在运行的恢复路径，并把课程主链纳入正式 Mac 发布门禁。

## 用户可见行为

- 当前模型失效或节点生成失败时，恢复页同时提供“重新生成当前节点”和“更换复盘模型”。更换模型后自动回到原关卡，课程地图和项目证据保持不变。
- 判分过程中退出 App 后，重启会把遗留的 `validating` 状态恢复为可重新提交的状态，保留原答案并明确显示“上次判分因应用退出而中断”。该提示只在恢复时出现，不把中断误记成答错。

## 数据与发布门禁

- 新增进程级迁移中断测试：子进程在 SQLite schema 事务中被 `SIGKILL`，主进程重新打开后验证旧数据、迁移备份、当前 schema 和 `integrity_check=ok`。
- `scripts/release-mac.sh` 在签名 App 上同时运行练习沙箱 smoke 与课程闯关 smoke，任一失败都不会进入 DMG 和 Apple 公证。
- `.github/workflows/macos-ci.yml` 使用相同的两条 packaged smoke；GitHub-hosted 执行仍需仓库 remote 后提供真实 workflow 记录。

## 验证

- 全量测试：`582 passed`。
- `bash -n scripts/release-mac.sh scripts/package-mac-qa.sh`：通过。
- `python -m compileall -q src tests`：通过。
- `git diff --check`：通过。
- `debrief-0.1.0-855-arm64-local-qa.dmg`：arm64、ad-hoc 签名、CRC、只读挂载、练习沙箱 smoke、课程闯关 smoke、两次复制安装和数据库保留全部通过。
- `/Applications/debrief.app`：已安装 Build 855，并在隔离数据目录正常启动、退出且数据库 `integrity_check=ok`。
- SHA-256：`502208f3f18fefea42f802e216c19cfad7ad60808360cf51c248c55e09b96af6`。

## 视觉证据

- `01-model-recovery.png`：模型失效时保留课程地图，并提供两条明确恢复命令。
- `02-grading-interrupted.png`：重启后原答案保持可见，判分状态明确回到“待重试”。

## 外部边界

Developer ID、Apple 公证凭据、GitHub-hosted arm64 workflow 和真实供应商计费请求仍需要外部账号与凭据，不能由本地 QA 结果替代。
