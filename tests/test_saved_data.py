"""Sanity checks on the files the pipeline commits. They check rules that must always hold,
not particular numbers, so they keep passing as new races are added."""
import json
from pathlib import Path

import pandas as pd
import pytest

import ranker
import train

FEATURES = Path("data/processed/features.csv")
PROBS = Path("data/predictions/backtest_probs.csv")
RACES = Path("data/predictions/backtests.csv")
INFO = Path("models/model_info.json")


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(FEATURES)


@pytest.fixture(scope="module")
def probs():
    return pd.read_csv(PROBS)


def test_one_row_per_driver_per_race(table):
    assert not table.duplicated(["season", "round", "driver"]).any()


def test_every_model_input_exists_in_the_feature_table(table):
    full = ranker.add_model_columns(table)
    assert set(ranker.FEATURES) <= set(full.columns)


def test_a_drivers_first_ever_race_has_no_career_record(table):
    # a career stat that is filled in for a debut race would mean the race saw its own result
    first = table.sort_values(["season", "round"]).groupby("driver").head(1)
    assert first["driver_podium_rate"].isna().all()
    assert first["driver_avg_finish"].isna().all()


def test_finish_positions_are_whole_numbers_within_the_field(table):
    finished = table.dropna(subset=["finish_position"])
    assert (finished["finish_position"] >= 1).all()
    assert (finished["finish_position"] <= finished.groupby(["season", "round"])["driver"].transform("size")).all()


def test_the_backtest_only_covers_seasons_that_were_predicted_from_earlier_ones(probs):
    assert probs["season"].min() >= train.FIRST_TEST


def test_chances_are_real_probabilities(probs):
    for column in ("win_chance", "podium_chance", "grid_win_chance", "grid_podium_chance"):
        assert probs[column].between(0, 1).all(), column


def test_each_race_has_one_winner_and_three_podium_places_worth_of_chance(probs):
    per_race = probs.groupby(["season", "round"]).agg(win=("win_chance", "sum"), podium=("podium_chance", "sum"))
    assert per_race["win"].between(0.98, 1.02).all()
    assert per_race["podium"].between(2.98, 3.02).all()


def test_each_race_has_exactly_one_winner_in_the_results(probs):
    wins = probs.groupby(["season", "round"])["win"].sum()
    assert (wins == 1).all()


def test_the_race_table_and_the_chance_table_cover_the_same_races(probs):
    races = pd.read_csv(RACES)
    a = set(map(tuple, races[["season", "round"]].to_numpy()))
    b = set(map(tuple, probs[["season", "round"]].drop_duplicates().to_numpy()))
    assert a == b


def test_the_saved_model_lists_the_features_the_code_expects():
    info = json.loads(INFO.read_text())
    assert info["features"] == ranker.FEATURES
