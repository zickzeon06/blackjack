import pytest

from core.rules.match_result import match_outcome


def observation(mine, theirs, over):
    return {"match_over": over, "viewer": {"hp": mine, "wins": 99}, "opponent": {"hp": theirs, "wins": 0}}


@pytest.mark.parametrize("mine,theirs,over,expected", [(0, 5, True, "loss"), (5, 0, True, "win"), (0, 0, True, "draw"), (1, 5, False, "ongoing")])
def test_hp_outcomes_ignore_small_round_wins(mine, theirs, over, expected):
    assert match_outcome(observation(mine, theirs, over)) == expected
