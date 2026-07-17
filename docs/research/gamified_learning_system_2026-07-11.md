# debrief 闯关学习系统调研与产品决策

日期：2026-07-11  
范围：Duolingo、Brilliant、Khan Academy、Codecademy 类产品、Mimo、DataCamp、Scrimba、Exercism、CodeCombat，以及游戏化、认知负荷、自我决定理论和教学代理研究。

> 历史说明：本文第 5-8 节保留了早期虚拟教师方案的研究过程；该方案已被后续产品决策取消，不属于当前交付目标。现行规则以 `docs/product/course_quest_core_goal.md` 为准：教学留在课程、证据、练习、修复与结算闭环中，不发布人物教师、头像对话或角色图片。

## 1. 研究问题

1. 哪些游戏机制真正推动学习，而不是只推动点击和刷分？
2. 零基础编程学习者卡住时，怎样降低挫败但不直接泄露答案？
3. 线性关卡、掌握度、复习、项目实践应怎样组织？
4. Mira 和 Rowan 应在何时出现、说什么、做什么，才形成陪伴而不打扰？
5. 哪些竞品机制不适合 debrief？

## 2. 核心结论

### 2.1 游戏化的对象必须是“真实学习行为”

积分、连续学习和动画本身不会产生知识。游戏化研究的总体效果为小到中等，效果取决于反馈、目标和活动设计，而不是组件数量。debrief 的奖励只能由代码证据、练习判分、修复闭环、间隔复习和课程完成触发。

产品约束：

- 不奖励打开页面、停留时长、重复点击或重复提交。
- 不使用随机奖励。
- 不允许同一证据重复获得 XP、掌握度或庆祝动画。
- 不以总 XP 代替概念掌握度。
- 用户请求提示不扣除既有 XP，不制造沉没成本。

### 2.2 路径负责降低选择负担，分支负责保留自主性

Duolingo 把课程改成线性路径，将间隔复习和故事嵌入主路线；这降低了“下一步学什么”的决策成本。Scrimba 则允许跳过，但建议通过挑战验证。debrief 应采用一条推荐主路，同时保留三种明确分支：回看证据、快速验证、进入修复。

产品决策：

- 默认只突出一个“下一步”。
- 已完成节点允许复习，不重复奖励普通 XP。
- 用户可跳到其他节点，但跨过前置概念时明确显示风险，不用锁链羞辱。
- 项目代码始终是路线来源，不能退化为通用 Python 题库。

### 2.3 小单元必须包含完整闭环

Brilliant 用逐步互动和定制反馈建立“aha moment”；Scrimba 把练习直接嵌在讲解中；CodeCombat 让代码立即改变可见结果。debrief 的一个微关卡不是一段文章，而是：

`观察项目证据 -> 作出预测 -> 运行或判分 -> 解释结果 -> 修复或归档`

每个微关卡应在 2 到 7 分钟内形成一次能力确认。忙碌模式可以只完成一个证据检查点，但不能用无意义点击维持连续学习。

### 2.4 错误反馈应保护能力感

自我决定理论强调自主、能力和关系。零基础用户把编译错误或错误答案理解成“我不适合编程”时，继续堆难题会破坏能力感。Worked example 与引导式自我解释研究支持在新手卡住时降低外在认知负荷。

debrief 的恢复阶梯：

1. 第一次错误：保持同型同难度，更换证据。
2. 第二次错误：缩短代码，减少干扰，只观察一个行为。
3. 第三次错误：增加一个不泄露答案的观察锚点。
4. 第四次及以后：微练习，只验证一个行为，最多两个选项。
5. 仍未通过：打开代码复盘，导师解释“为什么看这里”，再生成迁移题。

错误不扣 XP、不清空检查点、不打断既有连续学习。真正修复后给予 repair XP，因为奖励对象是恢复闭环，而不是失败本身。

### 2.5 掌握必须跨时间、跨题目验证

Khan Academy 区分 Familiar、Proficient、Mastered，并通过后续挑战确认掌握；Exercism 区分概念练习与迁移练习。debrief 现有 0-3 掌握阶梯应对应：

- 0 Encountered：在项目中被识别。
- 1 Practicing：完成一次有意义练习或修复。
- 2 Proficient：在不同题目或不同代码位置成功迁移。
- 3 Mastered：经过延迟复习仍能解释并验证。

单次正确不能直接 Mastered。课程完成可以推进一级，但最高级必须由延迟证据触发。

## 3. 竞品拆解

| 产品 | 主要机制 | 有效部分 | 风险 | debrief 取舍 |
|---|---|---|---|---|
| Duolingo | 线性路径、XP、连续学习、Quest、角色反馈、间隔复习 | 下一步明确；小单元；关键节点庆祝；复习进入主路 | 爱心、焦虑提醒、XP grinding、动画过密 | 采用路径、微目标、角色状态；拒绝扣命、随机奖励、强制排行 |
| Brilliant | 互动推理、逐步反馈、视觉发现、短练习 | 把复杂问题拆成可操作步骤；反馈贴近当前选择 | 容易停留在封闭谜题 | 用于概念预测与代码行为观察，最终必须回到项目 |
| Khan Academy | 分级掌握、推荐练习、延迟验证、技能报告 | 掌握不是一次正确；推荐基于表现 | 进度体系信息密度较高 | 保留 0-3 掌握梯，默认界面只显示当前变化 |
| Scrimba | 可编辑讲解、嵌入挑战、AI directional feedback | 学与做不分离；错误只给方向不泄露答案 | 依赖课程作者质量 | 代码证据旁直接练习；导师只提供观察方向 |
| Mimo | 移动端短课、连续学习、排行榜 | 低启动成本 | 容易碎片化和外在动机化 | 采用 2-7 分钟微关卡，不做排行榜中心化 |
| DataCamp | XP、课程/项目/练习、重复不刷分 | XP 与真实活动绑定；已完成内容不重复奖励 | 提示可能减少奖励，易让用户抗拒求助 | 重复证据不刷分，但求助不扣既有奖励 |
| Exercism | 概念练习、迁移练习、测试、导师 | 强调语言流畅度和迁移；测试反馈真实 | 对完全新手入口较硬 | 将项目概念练习与迁移练习分开 |
| CodeCombat | 关卡、代码驱动可见结果、AI hint | 代码结果即时可见；提示解释 why | 物品、货币和角色系统可能遮蔽学习 | 保留“代码改变状态”的即时反馈，不引入装备经济 |

## 4. debrief 闯关状态机

### 4.1 层级

- Route：一个项目的完整复盘路线。
- Part：一个有明确能力目标的章节。
- Lesson：一个概念与项目证据的教学节点。
- Checkpoint：一次可验证的学习动作。
- Repair Loop：错误后的降粒度恢复过程。
- Review Node：由间隔和掌握度触发的复习节点。

### 4.2 Lesson 状态

`locked-risk -> available -> observing -> predicting -> validating -> repairing -> verified -> archived -> review-due`

说明：`locked-risk` 不是不可点击，而是告诉用户缺少什么前置证据。所有状态变化必须由数据库事件或课程结构决定。

### 4.3 单次交互节奏

1. 进入：显示目标、预计 2-7 分钟、完成条件。
2. 观察：高亮一段真实代码，只问一个问题。
3. 作答：允许预测、运行或解释。
4. 反馈：先显示结果，再显示为什么。
5. 下一步：只有一个主动作；需要时提供“回看证据”次动作。
6. 归档：更新掌握度、XP、连续学习和下次复习时间。

## 5. 用户心理设计

### 5.1 能力感

- 肯定具体行为：“你识别了等待点”，不用“你真聪明”。
- 错误后先保留已获得进度，再给一个更小动作。
- 显示修复成功，而不是反复展示失败次数。
- 让用户运行真实代码得到可见结果。

### 5.2 自主性

- 陪伴强度可选：安静、标准、主动。
- 可选择导师，可随时切换，不影响评分和难度。
- 可回看、验证或进入修复；默认推荐一个动作。
- 允许跳过解释，但必须用挑战证明掌握。

### 5.3 关系感

- 导师记住的是学习证据和已完成修复，不虚构私人记忆。
- 导师不以失望、内疚或暧昧维持使用。
- 动画只在有意义事件出现，形成“他/她看见了这次进步”。
- 用户可关闭文字鼓励和动作，不影响学习功能。

## 6. Mira 与 Rowan

### 6.1 Mira：精准挑错者

核心行为：找到推理里被跳过的一步，用一个短问题让它显形。  
语言结构：`短质疑 -> 指向证据 -> 要求用户重述判断`。  
信任来源：判断准、不会空泛夸奖、承认用户真正做对的地方。  
边界：不傲娇、不调情、不刻薄、不故意卖关子。

动作词典：

- idle：低频视线停留，不循环摆动。
- observe：头像轻移向代码证据，冷色定位线出现一次。
- challenge：眉眼聚焦式轻缩放，问题节点亮起。
- correct：短促确认点头感，蓝黄端点接通。
- repair：先退半步再回到稳定位置，表示重新定位。
- part-complete：从下方主动切入，停在确认位置后退出。

### 6.2 Rowan：混乱压缩者

核心行为：把一团乱压缩成一个马上能执行的下一步。  
语言结构：`一句诊断 -> 一个动作 -> 一个原因`。  
信任来源：稳定、不接管问题、失败时不表示失望。  
边界：不英雄救场、不占有、不说教、不使用空泛热血口号。

动作词典：

- idle：低频呼吸式明暗变化，不位移。
- inspect：头像向错误区域轻移，橙色噪声收束为一条线。
- next-step：单个端点由暗转亮，强调唯一动作。
- correct：短促前移后稳定，表达“确认完成”。
- repair：散乱线段收束成可执行路径。
- part-complete：从侧前方切入，停在确认位置后退出。

## 7. 陪伴强度

| 模式 | 主动出现 | 文字密度 | 动画 |
|---|---|---|---|
| 安静 | 连续卡住、Part 完成、用户主动召唤 | 一句 | 仅关键节点 |
| 标准 | 首次进入、错误、修复、Part 完成 | 1-2 句 | 状态变化一次 |
| 主动 | 加入复习提醒、阶段回顾、风险提示 | 2-3 句 | 仍不使用持续循环 |

默认“标准”。模式只改变出现频率和表达密度，不改变题目、评分、知识顺序或奖励。

## 8. 动画技术原则

- 使用有限状态机，不使用无限随机动作。
- 角色状态与 `observing / validating / repairing / completed` 一一对应。
- 常驻状态不运行高频 QTimer；优先事件触发的一次性属性动画。
- 普通反馈 180-460ms，Part 完成 1.6-2.2s。
- 页面隐藏立即停止动画。
- `reduce motion` 下直接显示终态，不播放位移、缩放或闪烁。
- 动画不得遮挡代码、答案或下一步按钮。

## 9. 实施优先级

P0：状态机、真实事件、微目标、降粒度恢复、单一下一步。  
P1：关卡地图、复习节点、陪伴强度、导师状态动作。  
P2：阶段 Quest、项目迁移挑战、可选社交能力。  
不做：生命值、抽卡、随机宝箱、付费恢复、强制排行榜、羞辱式提醒。

## 10. 主要来源

- Duolingo path and spaced repetition: https://blog.duolingo.com/new-duolingo-home-screen-design/
- Duolingo teaching method and character presence: https://blog.duolingo.com/duolingo-teaching-method/
- Duolingo learning-well metric and quest incentives: https://blog.duolingo.com/time-spent-learning-well/
- Duolingo character animation state machines: https://blog.duolingo.com/world-character-visemes/
- Duolingo character posing: https://design.duolingo.com/illustration/characters
- Brilliant interactive learning: https://brilliant.org/faq/
- Khan Academy mastery: https://support.khanacademy.org/hc/en-us/articles/360007253831-What-is-self-paced-Mastery
- Scrimba instant feedback: https://scrimba.com/articles/instant-feedback/
- DataCamp XP and repeat behavior: https://support.datacamp.com/hc/en-us/articles/34043400793495-Understanding-XP-and-Progress-on-DataCamp
- Exercism track structure: https://exercism.org/docs/building/product/tracks
- CodeCombat hints: https://codecombat.com/features/
- Gamification meta-analysis: https://link.springer.com/article/10.1007/s10648-019-09498-w
- Self-determination theory in education: https://journals.sagepub.com/doi/10.1177/1477878509104318
- Worked examples for novice programming: https://eric.ed.gov/?id=EJ1476162
- Pedagogical agent umbrella review: https://journals.sagepub.com/doi/10.1177/07356331241288476
