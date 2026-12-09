# CS441 taxi trip duration | Rolling development validation

November 9, 2026

The histogram gradient booster reduced mean absolute error in every validation month from February to May 2025. Its advantage over the route and time median baseline ranged from 14.9% to 22.9%.

| Validation month | Prior-month training trips | Validation trips | Baseline MAE (min) | Booster MAE (min) | MAE reduction | 95% paired interval for booster minus baseline (min) |
|---|---:|---:|---:|---:|---:|---:|
| February | 24,991 | 25,000 | 4.093 | 3.157 | 22.9% | [−0.983, −0.884] |
| March | 49,984 | 25,000 | 3.838 | 3.094 | 19.4% | [−0.789, −0.698] |
| April | 74,996 | 25,000 | 3.840 | 3.219 | 16.2% | [−0.666, −0.576] |
| May | 99,996 | 25,000 | 4.303 | 3.662 | 14.9% | [−0.681, −0.598] |

For each fold, both models used the same earlier-month data. A training trip had to finish before the validation month started, so its duration would have been known at the cutoff. This excluded 9, 16, 4, and 4 otherwise eligible training trips. The booster uses origin and destination zones and the pickup hour, weekday, and month. The baseline uses the median for the route, three-hour block, and weekday/weekend group where training support permits, with progressively broader medians for sparse groups. The paired bootstrap resamples pickup dates within each validation month and retains trip-weighted errors. Input checks confirmed that the same trip key never appeared in training and validation in a fold.

This replay used the model and baseline settings from the October 25 development comparison. The replay scored the same May trips in the same order. Under the stricter training cutoff, the booster MAE changed from 3.648 to 3.662 minutes, a difference of 0.015 minutes. The May result and the three earlier folds measure temporal consistency on development data. They share an expanding history, and May informed earlier model selection. The bootstrap intervals describe within-month sampling uncertainty conditional on the fitted models. June remains reserved for final evaluation.

The inputs are the saved filtered samples of the [NYC Taxi and Limousine Commission trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page). The plan, per-trip predictions, metrics, and independent metric and baseline reconstruction are included alongside this note.

To reproduce, use the project's existing Python environment with scikit-learn 1.7.2 and pandas 2.2.3. From this folder, choose an empty output directory and run:

```sh
python run_rolling_backtest.py --project-root .. --out /path/to/empty/output
python verify_rolling_backtest.py --project-root .. --out /path/to/empty/output
```
