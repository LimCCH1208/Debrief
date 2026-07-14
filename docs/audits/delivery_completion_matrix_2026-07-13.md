# debrief Mac 交付完成度矩阵（2026-07-13）

本矩阵按总目标逐项核验证据。`已验证` 表示当前代码、测试与运行证据一致；`待外部验收` 表示实现已存在，但缺少真实凭据或外部服务；不以“有代码”替代完成声明。

| 目标 | 状态 | 当前证据 | 剩余事项 |
| --- | --- | --- | --- |
| 复盘入口不崩溃、五路由可达 | 已验证（实机与自动化） | `packaged_gui_walkthrough_2026-07-13.md`、`crash_report_regression_audit_2026-07-14.md`、`build_792_packaged_learning_journey_2026-07-14.md`、`build_825_course_first_startup_2026-07-15/README.md`；历史真实崩溃已定位为运行中的 `ImportWorker` 被析构，真实 QThread 回归证明扫描中关闭会先中断并等待；build 785 已实体点击五路由，build 792 已从课程地图完成两题、归档、教师反馈和正常退出；Build 825 又消除恢复课程前同步初始化代码文件树造成的假死入口；隔离沙箱启动的 `RegisterApplication` 报告与业务崩溃已区分 | 真实供应商网络抖动下的复盘仍待凭据验收 |
| 大型 Codex 项目进入复盘 | 已验证 | 隔离复制真实数据库，恢复 203GB `quant-New-project-2`；8469 条证据加载约 0.77 秒，五路由各约 0.06–0.11 秒，峰值 RSS 约 259MB；Build 825 将代码文件树改为进入证据页时才绑定，并在目录遍历前剪除 `.git`、`node_modules`、虚拟环境、构建产物和符号链接目录；真实 `screen-assistant` 数据副本恢复课程 0.303 秒、按需绑定证据 0.012 秒 | 正式签名包中重复一次实体点击 |
| Agent 项目发现与空状态 | 已验证 | 41 个已知 Agent 画像；未知 Agent 有通用画像；Build 824 本机实测扫描 9 家 / 8 项目；无项目时显示明确空状态；已有项目直接恢复本地索引；主项目入口现为原生“开始当前项目课程”按钮，其他项目行可听读名称、技术、入口线索和建议路线并可进入课程 | 新 Agent 格式变化需要持续维护解析器 |
| 外部模型官方直连与中转站 | 已验证（本地协议） | OpenAI、Anthropic、Gemini、DeepSeek 官方识别；OpenAI 兼容中转站；本地 relay 已通过真实 LiteLLM 完成模型发现、Bearer 认证、JSON mode、SSE 流式解析、课程骨架生成与后台 queue 更新；`build_804_provider_failure_recovery_audit_2026-07-14.md` 又覆盖 401、429、503、首字节前超时、半流中断与同模型有限重试；未配置密钥时不会误启动 worker，保存模型后自动续接 | 未使用用户真实密钥发起计费请求 |
| API 密钥安全 | 已验证（存储与错误路径） | 打包版优先 macOS Keychain；旧明文只在钥匙串写入成功后迁移；写入失败时仅保留当前会话，不再落盘回退；环境变量密钥不持久化；密钥不进入进程参数；当前真实配置 JSON 不含明文密钥；build 805 又阻止供应商原始异常与 Python traceback 进入复盘 UI，只显示不含请求细节的恢复提示 | 当前机器没有可用的 debrief Keychain 条目，需用户配置密钥后再做真实供应商请求验收 |
| 启动诊断与隐私 | 已验证 | 打包启动器真实故障测试会写入应用版本、运行上下文和 traceback；隔离数据目录生效；macOS/Linux 的应用数据目录强制为 `0700`，主数据库与 `crash.log` 强制为 `0600`，旧的宽松权限会在启动时修正；异常记录失败不会遮蔽原始异常 | Python 启动器执行前的原生加载器或系统级崩溃仍需依赖 macOS Crash Reports |
| 旧库升级与数据保护 | 已验证 | 用旧版 `user_knowledge` schema 和真实旧记录完成升级；迁移前通过 SQLite backup 保留 `0600` 的 `debrief.db.pre-v3.bak`；schema 与列升级处于同一事务；中途 SQL 故障测试证明新建对象回滚、旧记录保留且启动失败关闭数据库连接 | 后续 schema 版本需沿用独立版本备份名与同类迁移测试 |
| 后台真实进度驱动 UI | 已验证 | 课程骨架、节点、错题、聊天和日总结均从 worker progress 事件更新 queue、字符数和阶段；build 804 将模型重连写入课程、判分及错题 queue，build 805 又将同一真实事件接入代码复盘聊天和 inline review，显示原因、等待时间、尝试次数与所选模型 | 真实供应商的流式节奏仍需联网验收 |
| 零基础闯关教学 | 已验证 | 完整微课质量门：生活类比三行映射后必须回到真实代码规则；三个递进例子逐一展示结果并教会独立判断；正常关卡至少两道递进验证；不合格自动重做；答错→修复→答对→解锁测试通过；build 792 打包 App 实际完成一关两题、20 XP、归档 30 XP 和课程完成，SQLite 仅产生 3 条去重事件 | 需要真实用户学习观察来校准难度，不影响功能完成度 |
| 练习代码安全执行 | 已验证（真机边界） | `exercise_sandbox_audit_2026-07-13.md`、`build_797_exercise_sandbox_gate_2026-07-14.md`；独立 arm64 helper 不含 Qt，AST 双重校验、密钥环境隔离、64 KB 输出边界与资源限制保持不变；build 797 从正常权限和挂载 QA DMG 两次运行正式 smoke，安全代码输出 `12`，工作目录外文件读取与本机 socket 绑定均被 Seatbelt 拒绝 | 正式 Developer ID 包会在发布脚本中重跑同一门禁 |
| 双教师陪伴与反馈 | 已验证 | Mira / Rowan 可切换；教学 voice、答题反馈、反差夸赞、支持强度、Part 完成全屏一次性动画及减少动态效果均有测试；build 792 实机选择 Mira，并显示整套课程完成全屏反馈；`build_821_resource_integrity_2026-07-15/README.md` 又证明两张原始立绘像素未变、Display P3 配置有效，主导师卡片的完整教学风格文案不再被裁切 | 真实用户偏好与文案留存效果需产品数据验证 |
| 动态字号与键盘导航 | 已验证 | `build_799_typography_and_ax_navigation_audit_2026-07-14.md`、`build_803_readability_and_native_accessibility_audit_2026-07-14.md`、`build_817_route_accessibility_2026-07-15/README.md`、`build_819_replay_accessibility_2026-07-15/README.md`、`build_821_resource_integrity_2026-07-15/README.md`、`build_823_curriculum_accessibility_2026-07-15/README.md`、`build_824_project_entry_accessibility_2026-07-15/README.md`；顶部全局命令保持 15px，课程、证据、概念、轨迹和底部状态中的自绘内容达到 8-12pt 阅读基线；macOS 等宽字体只引用真实存在的 Menlo/Monaco，不再触发缺失别名回退；底部导航支持键盘切换，五个页面均有原生 AX 名称、说明与页面公告；概念账本保持原生树控件，复盘日按日期顺序暴露为可聚焦、可听读、可按键激活的原生按钮；Build 823 实机 AX 树确认 23 个课程关卡和 4 个 Part 分段可读，Build 824 又打通 Agent 主项目按钮及其他项目行到课程地图的原生语义和实机点击链路 | VoiceOver rotor 的主观分组效率仍需真实用户验收 |
| 性能与进程稳定性 | 已验证（本地模型） | 单实例、退出清理、SQLite 锁恢复、LiteLLM 延迟导入；最终四小时完成 2,853 次五路由切换、288 个课程线程、144 个聊天/练习线程、144 次判分和教师事件，0 错误、0 widget 增长、0 残留 dialog，预热后 RSS 增长 30.5MB，低于 96MB 门槛；build 804 又以故障注入验证限流、超时、5xx 和半流中断边界；Build 825 打包 App 用真实数据库副本在 0.376 秒进入课程，第二次 macOS AX 冷读 1.91 秒返回，代码证据树保持按需加载 | 真实供应商付费并发与限流头仍待凭据验收 |
| Apple Silicon CI | 已验证（本地等价命令） | `macos_ci_gate_audit_2026-07-14.md`、`build_818_monotonic_packaging_2026-07-15/README.md`；PR、main 和手动触发的 `macos-14` arm64 workflow 已纳入完整测试、单调构建号、版本、主程序与练习 helper 架构、签名、helper 无 Qt 和真实 Seatbelt smoke 门禁；仓库构建基线与共享解析器会拒绝低于已交付版本的产物；GitHub 当前官方 runner 表确认 `macos-14` 为 M1/arm64 | 当前仓库未配置 Git remote，首次 GitHub-hosted runner 与 artifact 上传记录待远端执行 |
| Apple Silicon Mac 打包 | 已验证（build 825） | `build_820_installed_replacement_2026-07-15/README.md`、`build_821_resource_integrity_2026-07-15/README.md`、`build_822_litellm_client_packaging_2026-07-15/README.md`、`build_823_curriculum_accessibility_2026-07-15/README.md`、`build_824_project_entry_accessibility_2026-07-15/README.md`、`build_825_course_first_startup_2026-07-15/README.md`；`debrief-0.1.0-825-arm64-local-qa.dmg` 通过 523 项测试、arm64 构建、ad-hoc 签名、CRC、只读镜像启动、复制安装、覆盖重装和数据库哈希保留；课程地图、Agent 项目入口和真实数据课程恢复均已在打包 App 中实机验证；SHA-256 为 `91ebd796bbd2e7523dcfe1cf885828f5a0430b2eb33a74dec5c14b351a5a1642` | 当前发行通道只支持 arm64；正式分发仍需 Developer ID 与 Apple 公证 |
| Developer ID 签名、公证、DMG | 待外部验收 | 本地 QA 链路已真实生成并校验 DMG，并覆盖镜像内启动、复制安装、覆盖重装、第二次启动与用户数据库保留；正式 `scripts/release-mac.sh` 已实现证书预检、Hardened Runtime 与安全时间戳验证、DMG、公证、完整 notary log 零问题校验、staple、Gatekeeper 和 SHA-256；`macos-release.yml` 又提供仅手动触发、临时 Keychain、失败必清理和只读仓库权限的远端发布路径 | 当前机器 `security find-identity` 返回 0 个有效身份，仓库无 remote 且尚未配置五项发布 secrets；需要真实 Developer ID / Notary 凭据后执行一次 Apple 验收 |

## 大型项目修复

此前从 Agent 卡片进入项目时会无条件重新导入，并且代码页先把整个项目的 Python 文件全部列出后才打开第一份证据。对 203GB 量化项目，这会造成没有必要的全目录扫描和内存压力。

当前行为：

- 数据库已有该路径时直接恢复本地索引和缓存课程。
- 只有用户明确点击“重新扫描”时才重新提取项目。
- 代码页找到第一份 Python 证据后立即停止遍历。
- 切换项目时清空旧会话、旧行上下文和旧课程对象，避免跨项目串数据。

效果图位于 `tools/test_reports/ui_audit/2026-07-13-large-project/`。

## 当前停止条件

代码侧仍可继续做长时稳定性和正式安装验收，但发布目标不能在缺少 Apple Developer ID 证书、公证 profile 与真实供应商联网验收的情况下标记为完成。
