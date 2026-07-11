from debrief.engine import mastery_ladder, xp_calculator


def test_mastery_ladder_correct_advances_one_step_and_caps():
    assert mastery_ladder.apply_grade(0, "correct") == 1
    assert mastery_ladder.apply_grade(2, "correct") == 2
    assert mastery_ladder.apply_review_pass(2) == 3
    assert mastery_ladder.apply_review_pass(3) == 3


def test_mastery_ladder_partial_and_wrong_are_conservative():
    assert mastery_ladder.apply_grade(2, "partial") == 2
    assert mastery_ladder.apply_grade(2, "wrong") == 2


def test_xp_for_grade_matches_product_table():
    assert xp_calculator.xp_for_grade("correct") == 10
    assert xp_calculator.xp_for_grade("partial") == 3
    assert xp_calculator.xp_for_grade("wrong") == 0
    assert xp_calculator.xp_for_grade("unknown") == 0
