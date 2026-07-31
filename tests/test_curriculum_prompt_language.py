from __future__ import annotations


def test_skeleton_prompt_uses_replay_route_planner_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.CURRICULUM_SKELETON_PROMPT

    assert "debrief 复盘路线规划器" in prompt
    assert "可复盘课程路线" in prompt
    assert "课程复盘路线的**唯一目的**" in prompt
    assert "title 是复盘线索式" in prompt
    assert "自己复盘一遍" in prompt
    assert "当前课季目标 8-14 关，硬上限 16 关" in prompt
    assert "复杂项目的旁支留给后续课季" in prompt
    assert "你是【AI 老师】" not in prompt
    assert "教学大纲的**唯一目的**" not in prompt
    assert "Part 2 项目讲解" not in prompt
    assert "自己讲一遍" not in prompt


def test_grade_prompt_uses_practice_calibration_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.CURRICULUM_GRADE_PROMPT

    assert "debrief 练习校准伙伴" in prompt
    assert "根据题型校准用户答案" in prompt
    assert "mcq 是概念选择题时" in prompt
    assert "练习校准铁律" in prompt
    assert "让用户回到代码证据再想" in prompt
    assert "你是【AI 老师】" not in prompt
    assert "判用户对一道 predict output 例题的答案" not in prompt
    assert "判分铁律" not in prompt


def test_lesson_detail_prompt_uses_replay_route_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.CURRICULUM_LESSON_DETAIL_PROMPT

    assert "debrief 复盘伙伴" in prompt
    assert "生成课程复盘路线" in prompt
    assert "课程复盘里的 + 例题里的" in prompt
    assert "## 2. 它是什么 (用类比复盘)" in prompt
    assert "三行映射" in prompt
    assert "不能依赖用户逐行点击" in prompt
    assert "一关必须完成一次完整教学" in prompt
    assert "三个例子必须各自完整包含结果" in prompt
    assert "先发生什么 → 接着发生什么 → 最后得到什么" in prompt
    assert "先 / 再 / 因为 / 所以" in prompt
    assert "至少 2 道不同层次的验证" in prompt
    assert '"checkpoint_role": "understanding"' in prompt
    assert '"checkpoint_role": "transfer"' in prompt
    assert '"concept_refs": ["从本课新概念逐字选择"]' in prompt
    assert "只能逐字选择上方“本课要新教的概念”" in prompt
    assert "正文三个例子和项目代码片段里都没有出现过的新变量" in prompt
    assert "你可以这样判断" in prompt
    assert "课程复盘里已经演示过同款用法" in prompt
    assert "不能只复述标准答案" in prompt
    assert "运行脚本时 `sys.path[0]` 通常是脚本所在目录" in prompt
    assert "不能笼统说“第一个元素通常是空字符串”" in prompt
    assert "`[project]` 表的 `dependencies = [...]` 字段" in prompt
    assert "直接运行 Python 不会自动安装依赖" in prompt
    assert "`pip install .`、`uv sync`" in prompt
    assert "版本说明符属于 Python packaging 规则" in prompt
    assert "`[project.scripts]` 和 `[project.gui-scripts]`" in prompt
    assert "安装后的命令入口" in prompt
    assert '命令名 = "模块路径:函数名"' in prompt
    assert "不能在没有源码证据时武断换算成项目相对文件路径" in prompt
    assert "`[project.entry-points]` 也是标准项目元数据" in prompt
    assert "`ModuleNotFoundError`" in prompt
    assert "`AttributeError`" in prompt
    assert "Windows 上不创建控制台窗口" in prompt
    assert "`self` 不是保留字" in prompt
    assert "第一个参数接收调用它的实例" in prompt
    assert "不能把 `print(obj)` 的结果承诺成真实内存地址" in prompt
    assert "`def capture() -> None:` 表示函数没有业务返回值" in prompt
    assert "不能把“按按钮”强行说成这段函数接收了输入" in prompt
    assert "复杂概念" in prompt
    assert "5-10 道" in prompt
    assert "你是【AI 老师】" not in prompt
    assert "用类比讲" not in prompt
    assert "讲解里的" not in prompt
    assert "讲解里已经演示过" not in prompt


def test_non_python_lesson_prompt_enforces_understanding_then_transfer() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.MULTILANGUAGE_CURRICULUM_LESSON_DETAIL_PROMPT

    assert '`checkpoint_role: "understanding"`' in prompt
    assert '`checkpoint_role: "transfer"`' in prompt
    assert '"concept_refs": ["从本关新概念逐字选择"]' in prompt
    assert "只能逐字选择上方“本关新概念”" in prompt
    assert "正文三个例子和项目片段都没出现过的新场景" in prompt


def test_course_prompts_ground_foundational_lessons_when_evidence_exists() -> None:
    from debrief.engine import debrief_prompter

    assert "能映射到真实代码时，优先绑定 user_code_refs" in (
        debrief_prompter.CURRICULUM_SKELETON_PROMPT
    )
    assert "能映射到真实文件和行号时就绑定" in (
        debrief_prompter.MULTILANGUAGE_CURRICULUM_SKELETON_PROMPT
    )


def test_retry_prompt_uses_replay_content_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.CURRICULUM_EXERCISE_RETRY_PROMPT

    assert "debrief 复盘伙伴" in prompt
    assert "课程复盘内容 (用户已看过)" in prompt
    assert "答案必须能从课程复盘里推出来" in prompt
    assert "课程复盘里同款用法的变体" in prompt
    assert "中的至少两个" in prompt
    assert "先看什么，再判断什么，所以得到什么" in prompt
    assert "这节课的讲解内容" not in prompt
    assert "答案必须能从讲解里推出来" not in prompt


def test_inline_review_prompt_uses_replay_cue_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.INLINE_REVIEW_PROMPT

    assert "debrief 段落复盘伙伴" in prompt
    assert "做短复盘" in prompt
    assert "绑定了一条复盘线索" in prompt
    assert "这一段的内容 + 这条复盘线索" in prompt
    assert "复盘语气" in prompt
    assert "你是用户的【AI 老师】" not in prompt
    assert "讲课" not in prompt
    assert "提了一个问题" not in prompt
    assert "用户的问题" not in prompt


def test_inline_review_messages_send_replay_cue_context() -> None:
    from debrief.engine import debrief_prompter

    messages = debrief_prompter.build_inline_review_messages(
        lesson_title="把 await 接回复盘路线",
        lesson_content_md="## 看复盘\n\nawait 会等待异步结果。",
        paragraph_text="这一段说明 await 为什么会暂停当前协程。",
        user_question="这里为什么要暂停?",
        user_profile={"mastered_concepts": ["print"]},
    )

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert "debrief 段落复盘伙伴" in messages[0]["content"]
    assert "复盘线索" in messages[0]["content"]
    assert "这一段说明 await 为什么会暂停当前协程。" in messages[0]["content"]
    assert "debrief 教学引擎 / 段落短复盘" in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": "这里为什么要暂停?"}


def test_inline_review_uses_the_active_course_language() -> None:
    from debrief.engine import debrief_prompter

    messages = debrief_prompter.build_inline_review_messages(
        lesson_title="Promise 如何接回页面状态",
        lesson_content_md="Promise 完成后会把结果交给下一步。",
        paragraph_text="这里的 await 会等待 Promise 完成。",
        user_question="这一步为什么要等？",
        language_name="TypeScript",
    )

    prompt = messages[0]["content"]
    assert "课程语言: TypeScript" in prompt
    assert "任何 TypeScript 关键字、类型或语法 token" in prompt
    assert "严禁把当前课程偷换成 Python" in prompt
    assert "任何 Python 关键字" not in prompt
