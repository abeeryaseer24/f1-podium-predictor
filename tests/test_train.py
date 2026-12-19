"""Scoring a predicted order, and the champion vs challenger rule (src/train.py)."""
import pandas as pd
import pytest

import train


def race_of(finishers):
    """A race where driver 'a' finished first, 'b' second and so on."""
    return pd.DataFrame({"driver": list(finishers), "finish_position": range(1, len(finishers) + 1)})


def test_a_perfect_prediction_scores_perfectly():
    race = race_of("abcdef")
    score = train.race_scores(race, list("abcdef"))
    assert score["podium_hits"] == 3
    assert score["winner_right"] is True
    assert score["order_match"] == pytest.approx(1.0)
    assert score["places_off"] == 0


def test_a_reversed_prediction_scores_badly():
    race = race_of("abcdef")
    score = train.race_scores(race, list("fedcba"))
    assert score["podium_hits"] == 0
    assert score["winner_right"] is False
    assert score["order_match"] == pytest.approx(-1.0)


def test_podium_hits_ignore_the_order_inside_the_podium():
    race = race_of("abcdef")
    assert train.race_scores(race, list("cabdef"))["podium_hits"] == 3
    assert train.race_scores(race, list("cabdef"))["winner_right"] is False


def test_places_off_counts_the_average_gap():
    race = race_of("abcd")
    # swapping the first two puts two drivers one place off: (1 + 1 + 0 + 0) / 4
    assert train.race_scores(race, list("bacd"))["places_off"] == pytest.approx(0.5)


def result(podium_hits, places_off):
    return {"podium_hits": podium_hits, "places_off": places_off}


def test_a_challenger_must_gain_the_full_margin_to_take_over():
    results = {"top10": result(2.00, 3.3), "top5": result(2.00 + train.MARGIN - 0.01, 3.2)}
    name, _ = train.choose("top10", results)
    assert name == "top10"


def test_a_clearly_better_challenger_takes_over():
    results = {"top10": result(2.00, 3.3), "top5": result(2.00 + train.MARGIN + 0.01, 3.2)}
    name, reason = train.choose("top10", results)
    assert name == "top5"
    assert "clearly better" in reason


def test_a_challenger_that_is_worse_on_the_whole_order_does_not_take_over():
    results = {"top10": result(2.00, 3.3), "top5": result(2.50, 3.5)}
    name, _ = train.choose("top10", results)
    assert name == "top10"


def test_the_best_of_several_challengers_wins():
    results = {"top10": result(2.00, 3.3), "top5": result(2.10, 3.2), "short-term": result(2.30, 3.2)}
    name, _ = train.choose("top10", results)
    assert name == "short-term"
