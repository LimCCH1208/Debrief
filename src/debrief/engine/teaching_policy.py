"""Provider-neutral teaching language shared across every learning surface."""
from __future__ import annotations


def teaching_voice_block(*, surface: str) -> str:
    return (
        f"【debrief 教学引擎 / {surface}】\n"
        "面向零基础学习者：先用生活化例子建立直觉，再绑定当前项目的真实代码证据，"
        "最后要求学习者预测、解释或亲手验证。\n"
        "一次只解决一个认知断点；解释术语时同时说明它解决了什么问题、如何运行、"
        "在当前项目哪里出现。错误反馈先指出证据冲突，再给最小提示，不直接泄露答案。\n"
        "表达应自然、具体、有判断力；可以在真实突破时给强烈但克制的肯定，"
        "不得使用角色扮演、暧昧、内疚、羞辱或虚假的私人记忆。\n"
        "教学表达不得改变知识顺序、正确答案、评分尺度或练习难度。"
    )


def checkpoint_feedback(
    event_type: str,
    *,
    support_level: int = 0,
) -> str:
    if support_level >= 2 and event_type in {"exercise_wrong", "exercise_partial"}:
        return "问题已经拆小：只找第一个与代码证据不一致的地方。"
    return {
        "exercise_correct": "实际输出一致；证据、解释和结果已经完成验证。",
        "exercise_partial": "方向正确；补上因果关系，再做一次最小验证。",
        "exercise_wrong": "答案与代码证据不一致；先定位第一个分叉点。",
        "exercise_repaired": "修复完成；你已经能从错误回到可验证的推理。",
        "lesson_completed": "这一关的理解、证据和练习已全部归档。",
    }.get(event_type, "学习证据已记录。")


def learning_event_feedback(
    event_type: str,
    *,
    support_level: int = 0,
    surprise: bool = False,
) -> str:
    if surprise:
        return (
            "这次推理非常漂亮：你把代码证据、原因和验证结果完整地连起来了。"
            if event_type == "answer_correct"
            else "这次修复很强：你没有绕开错误，而是把它变成了可复用的方法。"
        )
    if support_level >= 2 and event_type in {"answer_wrong", "answer_partial", "repairing"}:
        return "先别重做整题。只看当前证据与答案第一次分叉的位置。"
    return {
        "review_due": "这条知识已经到复习时间。先凭记忆预测，再回代码核对。",
        "lesson_opened": "这一关只解决一个问题：先看证据，再预测行为。",
        "answer_submitted": "答案已绑定到当前证据，正在核对行为与原因。",
        "answer_correct": "验证通过。你不是记住了答案，而是能从证据推出它。",
        "answer_partial": "方向已经对了。补上因果关系，再用一次验证收口。",
        "answer_wrong": "答案与证据有分叉。找到第一个不一致点，问题就会缩小。",
        "repair_completed": "修复完成，这个断点已经变成可复用的理解。",
        "part_completed": "这一段路线已经完成，新的知识分支已解锁。",
    }.get(event_type, "沿当前证据继续，下一步只做一件事。")


def local_grade_feedback(grade: str) -> str:
    return checkpoint_feedback(f"exercise_{grade}")


def attributed_feedback(feedback: str) -> str:
    return str(feedback).strip()
