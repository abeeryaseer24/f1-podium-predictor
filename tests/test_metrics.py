"""The scores used to grade the model's chances (src/report_card.py)."""
import numpy as np
import pandas as pd
import pytest

import report_card as rc


def test_brier_is_zero_for_perfect_chances():
    assert rc.brier([1, 0, 1, 0], [1, 0, 1, 0]) == 0.0


def test_brier_of_always_saying_half_is_a_quarter():
    assert rc.brier([0.5] * 4, [1, 0, 1, 0]) == pytest.approx(0.25)


def test_log_loss_known_value():
    # one right call at 80% and one wrong call at 80%
    expected = -(np.log(0.8) + np.log(0.2)) / 2
    assert rc.log_loss([0.8, 0.8], [1, 0]) == pytest.approx(expected)


def test_log_loss_survives_certain_chances():
    # a chance of exactly 0 or 1 is clipped, so a confident mistake is large but not infinite
    value = rc.log_loss([0.0, 1.0], [1, 0])
    assert np.isfinite(value) and value > 5


def test_confident_mistakes_cost_more_than_hedged_ones():
    assert rc.log_loss([0.95], [0]) > rc.log_loss([0.6], [0])


def test_skill_is_zero_against_itself_and_positive_when_better():
    y = [1, 0, 0, 1]
    base = [0.5, 0.5, 0.5, 0.5]
    assert rc.skill(base, base, y) == pytest.approx(0.0)
    assert rc.skill([0.9, 0.1, 0.1, 0.9], base, y) > 0.5


def test_skill_negative_when_worse_than_baseline():
    assert rc.skill([0.1, 0.9], [0.5, 0.5], [1, 0]) < 0


def test_calibration_bins_and_counts():
    p = [0.05, 0.05, 0.95, 0.95]
    y = [0, 0, 1, 1]
    table = rc.calibration(p, y)
    assert table["n"].sum() == 4
    low, high = table.iloc[0], table.iloc[-1]
    assert low["happened"] == 0 and high["happened"] == 1
    assert low["predicted"] == pytest.approx(0.05)


def test_calibration_puts_a_chance_of_one_in_the_top_bin():
    table = rc.calibration([1.0], [1])
    assert int(table["bin"].iloc[0]) == 9


def test_finish_ranges_cover_the_middle_share():
    probs = pd.DataFrame({"predicted_position": [1] * 10, "finish_position": list(range(1, 11))})
    row = rc.finish_ranges(probs, coverage=0.8).iloc[0]
    assert row["low"] <= row["median"] <= row["high"]
    assert row["n"] == 10
