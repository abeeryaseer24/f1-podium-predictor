# Model card: F1 finishing-order model

## What it does

Before each Grand Prix it ranks every driver in the field and gives each one a chance of winning and a chance of finishing on the podium. The ranking is built from information available once qualifying and grid penalties are known. It does not see anything from the race itself.

## Model

A Plackett-Luce ranking model. Each driver gets a strength score (a weighted sum of the inputs below), and the finishing order is modelled as repeated draws: first who finishes ahead of everyone, then who is best of the rest, and so on. The weights are fitted by maximum likelihood with SciPy's L-BFGS, with an L2 penalty of 1.0, on the first 10 finishers of each race. Chances come from replaying each race 5,000 times with Gumbel noise, so win chances in a race add up to about 100% and podium chances to about 300%.

Because the score is linear, every prediction can be broken into the contribution of each input. The app's "Why this pick?" panel shows exactly that.

Four recipes are retrained after every race (top 10, top 5, top 15 with stronger smoothing, and a short-term version with no career stats). A challenger replaces the live model only if it gains at least 0.05 podium drivers per race and is no worse on the whole order. Each decision is logged.

## Inputs

All inputs are compared within the same race. The 19 inputs fall into four groups:

- Grid and qualifying: grid position, qualifying position, the team's best qualifying time, the gap to the teammate, and grid position at this circuit.
- Form: recent finishing form for driver and team, the team's recent qualifying form, and the driver's average finish this season.
- Record: career podium rate and average finish, podium rate at this circuit for driver and constructor, how often the driver beats the teammate, and average places gained from the grid.
- Reliability: recent and career retirement rates.

Every form and record input is computed from earlier races only (shifted by one race before averaging). A driver's first race has no career record, and a test checks that.

## Data

Race results, grids, qualifying and the calendar from the Jolpica-F1 API (the Ergast successor), 4,826 driver entries. The data and predictions are committed to the repository and refreshed by a GitHub Actions job every 3 hours.

## How it was tested

Walk-forward backtest over 2022 to 2026, 115 races. Each season is predicted by a model trained only on earlier seasons, using the same recipe the live model uses. The baseline is the grid: finishing in starting order, and for chances, the podium rate each grid slot had in earlier seasons. The full tables are in [results.md](results.md).

| Measure | Model | Grid | Gap, 95% interval |
|---|---|---|---|
| Podium drivers right per race | 2.06 | 1.97 | +0.09 (-0.01 to +0.18) |
| Winner called right | 57% | 57% | -0.9 points (-4.3 to +2.6) |
| Spearman correlation, whole order | 0.675 | 0.631 | +0.043 (+0.023 to +0.065) |
| Places off per driver | 3.29 | 3.48 | -0.19 (-0.32 to -0.06) |
| Podium log loss | 0.222 | 0.239 | -0.017 (-0.032 to -0.003) |
| Podium Brier score | 0.0689 | 0.0698 | -0.0009 (-0.0042 to +0.0024) |

The intervals are bootstrap intervals over races. The model's advantage is clear for the whole finishing order and for log loss. It is not clear for podium drivers per race, winners or Brier score.

## Known limits

- The edge over qualifying order is small. Starting position already carries most of the signal, and in 2023 the grid was better than the model.
- Podium chances are overconfident at the top. Drivers given about 94% reached the podium 82% of the time, and those given about 86% did so 78% of the time. Mid-range chances (40% to 50%) are too low: 59% of those drivers made the podium.
- Finishing ranges are wide. The 80% range for the predicted winner runs from 1st to 5th, and for the predicted third place from 1st to 16th.
- Rain, safety cars, first-lap incidents and strategy gambles are not inputs. Retirements are only captured through past reliability rates.
- Rule changes, such as the 2026 regulations, reset how much old team and driver history is worth. The model has no way to know that beyond what the recent-form inputs pick up.
- About 115 races is a small test set. A gap of a few percent in any single season is within what luck can produce.

## Intended use

An educational and portfolio project for exploring race prediction. It is not suitable for betting or any decision with money at stake.

## Reproducing the numbers

```bash
pip install -r requirements-dev.txt
python src/results_table.py     # rebuilds docs/results.md from the saved backtests
pytest                          # unit tests and checks on the saved data
```
