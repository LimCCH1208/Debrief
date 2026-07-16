from debrief.engine.teaching_policy import (
    attributed_feedback,
    checkpoint_feedback,
    learning_event_feedback,
    local_grade_feedback,
    teaching_voice_block,
)


def test_teaching_policy_is_provider_neutral_and_project_grounded() -> None:
    prompt = teaching_voice_block(surface="课程节点讲解")

    assert "debrief 教学引擎" in prompt
    assert "生活化例子" in prompt
    assert "真实代码证据" in prompt
    assert "预测、解释或亲手验证" in prompt
    assert "不得使用角色扮演" in prompt
    assert "Mira" not in prompt and "Rowan" not in prompt


def test_teaching_feedback_scales_support_without_changing_standards() -> None:
    assert "证据" in checkpoint_feedback("exercise_correct")
    assert "拆小" in checkpoint_feedback("exercise_partial", support_level=2)
    assert local_grade_feedback("correct") == checkpoint_feedback("exercise_correct")
    assert attributed_feedback("答案一致") == "答案一致"


def test_learning_feedback_rewards_real_breakthroughs() -> None:
    normal = learning_event_feedback("answer_correct")
    surprise = learning_event_feedback("answer_correct", surprise=True)
    repaired = learning_event_feedback("repair_completed", surprise=True)

    assert normal != surprise
    assert "证据" in surprise and "漂亮" in surprise
    assert "修复" in repaired and "可复用" in repaired
