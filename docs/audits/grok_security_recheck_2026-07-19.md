# Grok 安全审查复核

日期：2026-07-20（基于 Build 993 源码复验）
复核对象：当前分支 `codex/review-crash-and-navigation`

本记录按当前磁盘源码和可执行测试重新取证。它不复述旧架构结论，也不把尚未在
Windows/Linux 托管 runner 上运行的代码写成正式平台验收。

## 结论

Grok 报告对旧三条 P1 的撤销判断正确。报告随后列出的当前 P1 和四条 P2/P3 中，
源码侧修复均已进入当前分支；剩余缺口是跨平台托管执行证据和第三方服务信任边界，
不是已知的本地鉴权绕过或代码执行漏洞。

| 审查项 | 当前状态 | 当前证据 |
| --- | --- | --- |
| 远程模型外发同意 | 已修复 | 同意绑定精确 provider + endpoint；缺字段或切换端点时在加载 LiteLLM 前失败关闭 |
| 密钥与身份脱敏 | 已修复，有残余风险 | 所有模型消息经过统一复制与递归脱敏入口；覆盖字符串、结构化 content、常见 API Key、Bearer token、JWT、私钥、数据库凭据 URL、口令和用户主目录；测试截获传给 LiteLLM 的最终参数 |
| Git `fsmonitor` / 注入配置 | 已修复 | 禁用仓库 `core.fsmonitor`、hooks 和 untracked cache；移除调用方注入的 Git 配置；真实恶意脚本夹具未执行 |
| `sandbox-exec` 生命周期 | 已做平台分流 | macOS 保持 Seatbelt；Linux 使用 Bubblewrap；Windows 冻结包使用无网络 capability 的 AppContainer |
| 非 macOS 练习能力说明 | 已修复 | README 明确各平台沙箱、失败关闭条件和“目标支持”口径 |
| 开发机明文 API Key | 已修复 | 三平台使用系统凭据存储；不可用或写入失败时只保留当前会话，不写 `config.json` |
| SQLite 单连接与大锁 | 已缓解并验证恢复 | 单进程连接启用 WAL、2 秒 `busy_timeout`、外键执行和事务化迁移；访问仍由进程内可重入锁序列化，跨进程写锁会有界等待而不是无限卡死 |

## 本轮复验

- 隐私、LLM 边界、Git 扫描、数据库迁移和三平台练习沙箱专项：`55 passed`。
- `tests/test_project_scanner.py` 包含真实仓库 `core.fsmonitor` 恶意脚本夹具；脚本没有执行。
- 供应商边界测试截获传给 `litellm.acompletion` 的结构化消息，确认原始本地提示词不被修改、外发副本中的密钥与数据库口令已删除。
- 当前 macOS 真机 Seatbelt 拒绝探针通过：工作目录外文件与本机网络同时被拒绝；安全练习输出 `42`。
- 练习调用链检查确认 Windows 使用 AppContainer 私有目录，Linux 使用 Bubblewrap，
  无可用 OS 沙箱时返回不可用状态，不回退为宿主机直接执行。
- Build 991 已安装到 `/Applications/debrief.app`；冻结产品、本地模型中继、数据库完整性、功耗和原生崩溃门禁均通过。

## 仍需诚实保留的风险

1. 自动脱敏只能识别已定义的常见凭据形态，不能判断业务代码里的任意商业秘密。
2. Windows AppContainer 和 Linux Bubblewrap 尚缺当前仓库目标提交的 hosted runner 实跑记录；
   在此之前 README 继续使用“目标支持”，不提升为正式验收。
3. macOS Seatbelt 当前拒绝探针真实通过，但 `/usr/bin/sandbox-exec` 属于 Apple 已弃用接口；
   发布门禁必须继续把命令缺失或拒绝 profile 视为不可用，不能降级到宿主机执行。
4. 用户仍需判断所选官方模型或中转站的运营方与隐私条款；端点同意不能替代服务方信任。
5. 仓库没有 remote，且根目录尚无所有者选定的 SPDX `LICENSE`，因此不能声称已可公开发布。

## 对 Grok 建议的处理顺序

不再重复修改已闭环的五项。下一发布阶段应先由项目所有者选定许可证并建立远端仓库，
随后以 GitHub Windows、macOS、Ubuntu 三平台工作流的真实结果作为支持声明升级门槛。
