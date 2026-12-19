"""The Plackett-Luce ranking model (src/ranker.py), on small made-up races."""
import numpy as np
import pandas as pd
import pytest

import ranker

FEATURES = ["log_grid", "driver_form_finish"]


def make_races(n_races=40, n_drivers=10, seed=1):
    """Races where a better grid and better form really do finish higher, plus some noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for race in range(n_races):
        grid = rng.permutation(n_drivers) + 1
        form = rng.uniform(1, n_drivers, n_drivers)
        skill = -0.6 * np.log(grid) - 0.15 * form + rng.gumbel(size=n_drivers) * 0.5
        finish = (-skill).argsort().argsort() + 1
        for d in range(n_drivers):
            rows.append({"season": 2020 + race // 20, "round": race % 20 + 1, "driver": f"d{d}",
                         "log_grid": np.log(grid[d]), "driver_form_finish": form[d],
                         "finish_position": int(finish[d]), "podium": int(finish[d] <= 3)})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def fitted():
    train = make_races()
    return ranker.fit(train, features=FEATURES), train


def test_it_learns_that_a_worse_grid_and_worse_form_hurt(fitted):
    model, _ = fitted
    assert model["weights"]["log_grid"] < 0
    assert model["weights"]["driver_form_finish"] < 0


def test_predicted_positions_follow_strength(fitted):
    model, _ = fitted
    race = make_races(n_races=1, seed=7)
    out = ranker.predict(model, race)
    assert out["predicted_position"].tolist() == list(range(1, len(race) + 1))
    assert out["strength"].is_monotonic_decreasing


def test_chances_add_up_to_one_winner_and_three_podium_places(fitted):
    model, _ = fitted
    out = ranker.predict(model, make_races(n_races=1, seed=8))
    assert out["win_chance"].sum() == pytest.approx(100, abs=1.0)
    assert out["podium_chance"].sum() == pytest.approx(300, abs=1.0)


def test_predictions_do_not_change_between_runs(fitted):
    model, _ = fitted
    race = make_races(n_races=1, seed=9)
    first = ranker.predict(model, race)["podium_chance"].tolist()
    second = ranker.predict(model, race)["podium_chance"].tolist()
    assert first == second


def test_the_model_ranks_better_than_chance_on_unseen_races(fitted):
    model, _ = fitted
    test = make_races(n_races=30, seed=99)
    correlations = []
    for _, race in test.groupby(["season", "round"]):
        out = ranker.predict(model, race)
        correlations.append(out["predicted_position"].corr(out["finish_position"], method="spearman"))
    assert np.mean(correlations) > 0.3


def test_features_are_compared_within_each_race():
    # adding the same amount to every driver of one race must not change the inputs
    race = make_races(n_races=1, seed=3)
    shifted = race.assign(driver_form_finish=race["driver_form_finish"] + 5)
    a, _, _ = ranker.race_matrix(race, features=FEATURES)
    b, _, _ = ranker.race_matrix(shifted, features=FEATURES)
    # the two matrices are scaled by their own spread, which is unchanged by a shift
    assert np.allclose(a, b)


def test_stronger_luck_flattens_the_chances():
    s = np.array([2.0, 1.0, 0.0, -1.0, -2.0])
    little, _, _ = ranker.chances(s, luck=0.5, n=4000)
    lots, _, _ = ranker.chances(s, luck=2.0, n=4000)
    assert little[0] > lots[0]


def test_every_recipe_names_features_the_model_knows():
    for recipe in ranker.RECIPES.values():
        assert set(recipe["features"]) <= set(ranker.FEATURES)
    assert ranker.DEFAULT_RECIPE in ranker.RECIPES
