"""No race may see its own result or the future (src/features.py)."""
import pandas as pd
import pytest

import features


def small_history():
    rows = []
    for rnd, finish in enumerate([1, 5, 2, 8, 3], start=1):
        rows.append({"season": 2024, "round": rnd, "driver": "x", "circuit": "c",
                     "finish_position": finish, "podium": int(finish <= 3)})
    return pd.DataFrame(rows)


def test_past_mean_never_includes_the_race_itself():
    df = small_history()
    out = features.past_mean(df, ["driver"], "finish_position")
    assert pd.isna(out.iloc[0])
    assert out.iloc[1] == pytest.approx(1)              # only round 1
    assert out.iloc[2] == pytest.approx((1 + 5) / 2)     # rounds 1 and 2
    assert out.iloc[4] == pytest.approx((1 + 5 + 2 + 8) / 4)


def test_changing_a_result_does_not_change_that_races_own_feature():
    df = small_history()
    before = features.past_mean(df, ["driver"], "finish_position")
    df.loc[3, "finish_position"] = 20
    after = features.past_mean(df, ["driver"], "finish_position")
    assert before.iloc[3] == pytest.approx(after.iloc[3])      # round 4 did not see itself
    assert before.iloc[4] != pytest.approx(after.iloc[4])      # round 5 did see round 4


def test_rolling_form_only_uses_the_last_few_earlier_races():
    df = small_history()
    out = features.rolling_past(df, ["driver"], "finish_position", 2)
    assert pd.isna(out.iloc[0])
    assert out.iloc[3] == pytest.approx((5 + 2) / 2)           # rounds 2 and 3, not 4
    assert out.iloc[4] == pytest.approx((2 + 8) / 2)


def test_groups_do_not_leak_into_each_other():
    df = small_history()
    other = df.assign(driver="y", finish_position=20)
    both = pd.concat([df, other], ignore_index=True)
    out = features.past_mean(both, ["driver"], "finish_position")
    assert out.iloc[1] == pytest.approx(1)                     # driver x unaffected by driver y
