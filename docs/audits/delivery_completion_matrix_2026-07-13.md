# debrief Mac 交付完成度矩阵（更新至 2026-07-16 / Build 850）

本矩阵按总目标逐项核验证据。`已验证` 表示当前代码、测试与运行证据一致；`待外部验收` 表示实现已存在，但缺少真实凭据或外部服务；不以“有代码”替代完成声明。

| 目标 | 状态 | 当前证据 | 剩余事项 |
| --- | --- | --- | --- |
| 复盘入口不崩溃、五路由可达 | 已验证（实机与自动化） | `packaged_gui_walkthrough_2026-07-13.md`、`crash_report_regression_audit_2026-07-14.md`、`build_792_packaged_learning_journey_2026-07-14.md`、`build_825_course_first_startup_2026-07-15/README.md`、`build_826_ax_stable_code_review_2026-07-15/README.md`、`build_834_atomic_import_teacher_motion_2026-07-15/README.md`；历史 `ImportWorker` 析构崩溃和 Build 825 的 macOS AX / `QFileSystemModel` 并发枚举崩溃均有真实 `.ips` 根因证据与回归；Build 826 打包 App 连续读取完整 AX 树后仍存活；Build 834 又将项目、概念和 Agent 历史改为扫描完成后一次性事务发布，取消首次导入不会留下被误当成可恢复项目的残缺索引 | 真实供应商网络抖动下的复盘仍待凭据验收 |
| 大型 Codex 项目进入复盘 | 已验证 | 隔离复制真实数据库，恢复 203GB `quant-New-project-2`；8469 条证据加载约 0.77 秒，五路由各约 0.06–0.11 秒，峰值 RSS 约 259MB；Build 825 将代码文件树改为进入证据页时才绑定，并在目录遍历前剪除噪音和符号链接目录；Build 826 再将后台变动的文件模型改为单层同步、展开时按需加载的稳定模型；Build 849 用最终打包 App 单击 Codex 项目入口，重新索引 1081 个代码文件、12884 个概念和 3336 条 Agent 轨迹后进入课程等待模型页，应用未退出且正常关闭 | 正式 Developer ID 签名包仍需重复一次实体点击 |
| Agent 项目发现与空状态 | 已验证 | 41 个已知 Agent 画像；未知 Agent 有通用画像；Build 827 全新配置实测扫描 9 家 / 8 项目；无项目 Agent 明确报告检查范围和 0 条路线，并提供可聚焦、可听读的“选择项目文件夹”命令；实机激活后打开原生 macOS 文件夹选择器；Build 845 恢复 Agent 选择页为启动首页；Build 846 让项目相关路由在选中项目前保持不可用；Build 849 将项目行的“进入课程”改为真实可聚焦按钮并抑制同项目重复激活；Build 850 为自动候选探测增加 256 目录预算，真实全新配置在 8.83 秒内发布 9 家 / 8 个项目，且正式项目导入仍保持完整扫描 | 新 Agent 格式变化需要持续维护解析器；极深且前 256 个目录无代码的自动候选需手动选择文件夹 |
| 外部模型官方直连与中转站 | 已验证（本地协议） | OpenAI、Anthropic、Gemini、DeepSeek 官方识别；OpenAI 兼容中转站；本地 relay 已通过真实 LiteLLM 完成模型发现、Bearer 认证、JSON mode、SSE 流式解析、课程骨架生成与后台 queue 更新；build 804 覆盖 401、429、503、超时、半流中断与有限重试；Build 827 移除第三方中转站和模型的隐式默认值；Build 828 用全新打包 App 实际完成“课程等待模型 → 填写自有中转站 → 读取可用模型 → 保存 → 自动续建 5 关课程地图”；Build 830 又沿同一外部模型链路完成完整微课、两题判分、50 XP、归档和下一关解锁 | 未使用用户真实密钥发起计费请求 |
| API 密钥安全 | 已验证（存储、重启与错误路径） | 打包版使用 macOS Security Framework 的 `SecItem` API，不再通过子进程传递密钥；旧明文只在钥匙串写入成功后迁移；写入失败时仅保留当前会话，不落盘回退；环境变量密钥不持久化；Build 827 证明全新配置不含隐式端点、模型或密钥；Build 829 使用独立 bundle、数据目录和 Keychain service 完成真实两次启动：首次写入后 `config.json` 不含 API Key，第二次启动自动恢复路由和掩码密钥，最后成功删除 QA 条目 | 正式 Developer ID 包仍需用真实供应商密钥做一次计费链路验收 |
| 启动诊断与隐私 | 已验证 | 打包启动器真实故障测试会写入应用版本、运行上下文和 traceback；隔离数据目录生效；macOS/Linux 的应用数据目录强制为 `0700`，主数据库与 `crash.log` 强制为 `0600`，旧的宽松权限会在启动时修正；异常记录失败不会遮蔽原始异常 | Python 启动器执行前的原生加载器或系统级崩溃仍需依赖 macOS Crash Reports |
| 旧库升级与数据保护 | 已验证 | 用旧版 `user_knowledge` schema 和真实旧记录完成升级；迁移前通过 SQLite backup 保留 `0600` 的 `debrief.db.pre-v3.bak`；schema 与列升级处于同一事务；中途 SQL 故障测试证明新建对象回滚、旧记录保留且启动失败关闭数据库连接 | 后续 schema 版本需沿用独立版本备份名与同类迁移测试 |
| 后台真实进度驱动 UI | 已验证 | 课程骨架、节点、错题、聊天和日总结均从 worker progress 事件更新 queue、字符数和阶段；build 804 将模型重连写入课程、判分及错题 queue，build 805 又将同一真实事件接入代码复盘聊天和 inline review，显示原因、等待时间、尝试次数与所选模型；Build 834 修复课程页、项目路径和实时模型队列“存在 timer 但显示时未启动”的断链，并用一个 132ms 可见态时钟统一驱动，隐藏后停止；Build 836 移除队列标题中写死的 DeepSeek 名称，官方 Claude、Gemini、OpenAI、DeepSeek 与自定义中转模型均显示后台事件携带的真实模型名和字符数 | 真实供应商的流式节奏仍需联网验收 |
| 零基础闯关教学 | 已验证 | 完整微课质量门：生活类比三行映射后必须回到真实代码规则；三个递进例子逐一展示结果并教会独立判断；正常关卡至少两道递进验证；不合格自动重做；答错→修复→答对→解锁测试通过；build 792 打包 App 完成一关两题、20 XP、归档 30 XP 和课程完成；Build 830 又从真实外部模型选择开始，在隔离打包 App 中生成完整初学者课程并完成同一闭环；Build 848 用最终打包 App 从 Agent 主页进入真实 `debrief` 项目，故意答错后生成同型新题，修复获得 15 XP、归档获得 30 XP，重启后 55 XP、第一关归档和第二关解锁均保留；`build_848_full_quest_journey/README.md` 保存 SQLite 与九张前台证据 | 需要真实用户学习观察来校准难度，不影响功能完成度 |
| 练习代码安全执行 | 已验证（真机边界） | `exercise_sandbox_audit_2026-07-13.md`、`build_797_exercise_sandbox_gate_2026-07-14.md`；独立 arm64 helper 不含 Qt，AST 双重校验、密钥环境隔离、64 KB 输出边界与资源限制保持不变；build 797 从正常权限和挂载 QA DMG 两次运行正式 smoke，安全代码输出 `12`，工作目录外文件读取与本机 socket 绑定均被 Seatbelt 拒绝 | 正式 Developer ID 包会在发布脚本中重跑同一门禁 |
| 统一教学引擎与关卡反馈 | 已验证 | Build 842 按最新产品决定移除人物教师、首次选人、头像对话、人物结算和相关打包资源；所有模型共享 provider-neutral 教学契约：先用生活类比建立直觉，再绑定真实项目证据，最后预测或验证。Build 843 把关卡开场和课程结算保留为学习者主动确认的叙事节点，并将即时反馈改成不抢焦点的短动画。Build 844/845 又给错题修复增加 provider-neutral harness、语义质量门和证据拆解，明确禁止虚拟教师人设，同时保留答错不扣分、练习自动拆小和修复完成反馈；Build 847 删除仓库内最后四张 Mira / Rowan 遗留图片并增加人物资源不得返回 macOS 包的门禁；Build 848 补齐 deterministic QA relay 的判分与补救协议，并在最终打包 App 中实际跑通答错、补救、结算、解锁和重启恢复，证明教学状态来自后端事件而非静态 UI；`build_848_full_quest_journey/` 保存完整证据 | 需要真实零基础用户观察来校准节奏、难度和反馈强度 |
| 动态字号与键盘导航 | 已验证 | `build_799_typography_and_ax_navigation_audit_2026-07-14.md`、`build_803_readability_and_native_accessibility_audit_2026-07-14.md`、`build_817_route_accessibility_2026-07-15/README.md`、`build_819_replay_accessibility_2026-07-15/README.md`、`build_821_resource_integrity_2026-07-15/README.md`、`build_823_curriculum_accessibility_2026-07-15/README.md`、`build_824_project_entry_accessibility_2026-07-15/README.md`；顶部全局命令保持 15px，课程、证据、概念、轨迹和底部状态中的自绘内容达到 8-12pt 阅读基线；macOS 等宽字体只引用真实存在的 Menlo/Monaco，不再触发缺失别名回退；底部导航支持键盘切换，五个页面均有原生 AX 名称、说明与页面公告；概念账本保持原生树控件，复盘日按日期顺序暴露为可聚焦、可听读、可按键激活的原生按钮；Build 823 实机 AX 树确认 23 个课程关卡和 4 个 Part 分段可读，Build 824 又打通 Agent 主项目按钮及其他项目行到课程地图的原生语义和实机点击链路 | VoiceOver rotor 的主观分组效率仍需真实用户验收 |
| 性能与进程稳定性 | 已验证（本地模型） | 单实例、退出清理、SQLite 锁恢复、LiteLLM 延迟导入；历史四小时门禁完成 2,853 次五路由切换、288 个课程线程和 144 个聊天/练习线程，0 错误、0 widget 增长、0 残留 dialog，预热后 RSS 增长 30.5MB。人物系统移除后的 Build 842 又在动画开启状态完成 180 秒、634 次五路由切换、4 个教学 worker、2 个面板线程、3 次学习信号、1 次设置与模型弹窗循环，0 widget 增长、0 残留 dialog、0 错误，预热后 RSS 增长 5.094MB；Build 850 修复宽泛 Agent 候选触发的无界目录探测，真实首次扫描由超过一分钟无结果降至约 8.83 秒，并正常退出无残留进程；soak harness 要求聊天真实成功，并将沙箱成功与外层 Seatbelt 安全拦截分开计数 | 真实供应商付费并发与限流头仍待凭据验收 |
| Apple Silicon CI | 已验证（本地等价命令） | `macos_ci_gate_audit_2026-07-14.md`、`build_818_monotonic_packaging_2026-07-15/README.md`；PR、main 和手动触发的 `macos-14` arm64 workflow 已纳入完整测试、单调构建号、版本、主程序与练习 helper 架构、签名、helper 无 Qt 和真实 Seatbelt smoke 门禁；仓库构建基线与共享解析器会拒绝低于已交付版本的产物；GitHub 当前官方 runner 表确认 `macos-14` 为 M1/arm64 | 当前仓库未配置 Git remote，首次 GitHub-hosted runner 与 artifact 上传记录待远端执行 |
| Apple Silicon Mac 打包 | 已验证（Build 850） | `build_820_installed_replacement_2026-07-15/README.md` 至 `build_850_responsive_first_run/README.md`；`debrief-0.1.0-850-arm64-local-qa.dmg` 通过 558 项测试、arm64 构建、ad-hoc 签名、CRC、只读镜像启动、复制安装、第二次启动、练习沙箱 smoke、无网络关卡流程 smoke 和数据库保留。Build 848 已覆盖完整关卡与重启恢复；Build 849 用最终包验证大型 Codex 项目单次导入；Build 850 又在 1159 x 768 可见桌面验证完整首屏、8.83 秒首次扫描、Hermes 详情进入/返回和正常退出；SHA-256 为 `dbd72ea503138a149f2524a1da2700b821277ad957324b1b309f9b4d97ce2cf5` | 当前发行通道只支持 arm64；正式分发仍需 Developer ID 与 Apple 公证 |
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

内部 QA 代码、稳定性、安装与课程闭环证据已更新到 Build 850；Build 848 已从 Agent 主页跑通真实项目课程的答错、同型补救、归档、解锁与重启恢复，Build 849 消除了项目行重复激活并实机完成 203 GB Codex 项目的单次导入，Build 850 又补齐小屏首屏和首次自动发现的性能验收。当前机器再次确认 `0 valid identities found`，且 `debrief-notary` profile 不可访问。正式发布目标仍不能在缺少 Apple Developer ID 证书、公证 profile、首次 GitHub-hosted arm64 workflow 记录与真实供应商计费链路验收的情况下标记为完成。
