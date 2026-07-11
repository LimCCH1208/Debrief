from debrief.engine import mastery_ladder, variable_reward, xp_calculator


def test_mastery_ladder_correct_advances_one_step_and_caps():
    assert mastery_ladder.apply_grade(0, "correct") == 1
    assert mastery_ladder.apply_grade(2, "correct") == 3
    assert mastery_ladder.apply_grade(3, "correct") == 3


def test_mastery_ladder_partial_and_wrong_are_conservative():
    assert mastery_ladder.apply_grade(2, "partial") == 2
    assert mastery_ladder.apply_grade(2, "wrong") == 2


def test_xp_for_grade_matches_product_table():
    assert xp_calculator.xp_for_grade("correct") == 10
    assert xp_calculator.xp_for_grade("partial") == 3
    assert xp_calculator.xp_for_grade("wrong") == 0
    assert xp_calculator.xp_for_grade("unknown") == 0


class _RiggedRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value

    def choice(self, seq):
        return seq[0]


def test_variable_reward_roll_is_deterministic_with_injected_rng():
    assert variable_reward.roll(probability=0.15, rng=_RiggedRng(0.99)) is None
    reward = variable_reward.roll(probability=0.15, rng=_RiggedRng(0.01))
    assert reward["kind"] == "bonus_xp"
    assert reward["xp"] == 50
