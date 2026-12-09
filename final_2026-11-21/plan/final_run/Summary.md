# CS441 taxi travel time | Final held-out evaluation, June 2025

> FINAL - held-out evaluation on the June 2025 test month under the frozen plan.

Created 2026-11-21T22:10:01.106392+00:00 (UTC). Plan SHA-256 at run time: `771058869c004f9bd8f4a22d0bbc4f80e8f14b1e50dbeeeae6e1097e117dc1f5`. Script SHA-256: `e745e9e13c4fcd2a529f543ec4c621b32be07f1820b5b191afcf992c0375fad8`.

## Gates

| Check | Result |
|---|---|
| Library versions equal development | passed |
| Development inputs match recorded SHA-256 | passed |
| Stored development predictions reproduced exactly (17 fits: 7 main models, 4 feature controls, 6 learning-curve subsets; subset row IDs equal) | passed |
| Final (June) training-set sizes equal the plan, from the development samples | passed |
| June file size and SHA-256 match Test_Source_Record.json and the download record | passed |
| Test_Source_Record.json was written after the freeze that FROZEN.json names | passed |
| FROZEN.json matches the plan and this script | passed |
| No completed final run exists in this folder | passed |

## Training sets

- Primary (expanding window): pickup months 2025-01, 2025-02, 2025-03, 2025-04, 2025-05; 125,000 candidate rows, 11 removed because the drop-off was at or after 2025-06-01T00:00:00, 124,989 used.
- Anchor (January-April): pickup months 2025-01, 2025-02, 2025-03, 2025-04; 100,000 candidate rows, 0 removed because the drop-off was at or after 2025-06-01T00:00:00, 100,000 used.
- Learning-curve subsets of the primary rows: 1/4 = 31,247 rows, 1/2 = 62,494 rows, 1/1 = 124,989 rows.

Test sample: 25,000 trips on 30 pickup dates from 64 pickup zones; 74 trips on routes unseen in training; 3 duplicated trip keys.

## Main comparison (all models scored on the same trips)

| Model | MAE (min) | 90th pct. abs. error | Peak MAE | Off-peak MAE | Mean signed error | Boosting-31 minus model, 95% CI by trip | 95% CI by day |
|---|---:|---:|---:|---:|---:|---:|---:|
| Global median | 6.076 | 12.783 | 6.219 | 5.990 | −2.086 | −2.752 [−2.805, −2.699] | [−2.819, −2.681] |
| Route median | 3.934 | 8.517 | 3.924 | 3.941 | −1.351 | −0.610 [−0.642, −0.578] | [−0.672, −0.551] |
| Route + hour median | 3.930 | 8.392 | 3.933 | 3.928 | −1.176 | −0.606 [−0.637, −0.574] | [−0.660, −0.553] |
| Route + 3-hour block + weekend median | 3.868 | 8.267 | 3.884 | 3.858 | −1.121 | −0.543 [−0.574, −0.513] | [−0.592, −0.498] |
| Ridge, one-hot inputs | 5.734 | 11.666 | 5.901 | 5.632 | −0.595 | −2.409 [−2.457, −2.362] | [−2.466, −2.351] |
| Boosting, 15 leaves | 3.435 | 7.049 | 3.602 | 3.335 | −0.476 | −0.111 [−0.124, −0.099] | [−0.129, −0.093] |
| Boosting, 31 leaves | 3.324 | 6.800 | 3.487 | 3.226 | −0.376 | reference | reference |

Peak hours are 07:00-09:59 and 16:00-19:59 on all days. A negative difference favors the boosting model. Mean signed error is prediction minus actual; a negative value means trips took longer than predicted on average.

## Primary comparison: boosting (31 leaves) versus route + 3-hour block + weekend median

- MAE 3.324 versus 3.868 minutes; relative reduction 14.1%.
- Paired by trip (primary test): mean difference −0.543 minutes, 95% t-interval [−0.574, −0.513], two-sided p < 1e-16 (n = 25,000).
- Trip bootstrap (10,000 draws): difference [−0.574, −0.513]; relative reduction [13.4%, 14.8%].
- Clustered by pickup dates (R1), 30 clusters: difference [−0.592, −0.498]; relative reduction [13.0%, 15.2%]; boosting has the lower error in 30 of 30 clusters and the higher error in 0 (two-sided sign test p 1.9e-09).
- Clustered by pickup zones (R2), 64 clusters: difference [−0.645, −0.465]; relative reduction [12.3%, 16.2%]; boosting has the lower error in 63 of 64 clusters and the higher error in 1 (two-sided sign test p < 1e-16).

## Pre-specified criteria

| Criterion | Met |
|---|---|
| C1_primary_model_mae_at_most_5_minutes | yes |
| C2_relative_mae_reduction_at_least_10_percent | yes |
| C3_significantly_better_paired_by_trip | yes |
| R1_day_cluster_interval_below_zero | yes |
| R2_pickup_zone_cluster_interval_below_zero | yes |
| C2_supplementary_trip_bootstrap_lower_bound_at_least_10_percent | yes |

Pre-specified result statement (plan Section 7, chosen by the script): **The proposal's targets were met on held-out June 2025 data, and the improvement over the strongest baseline selected on May in development (route + 3-hour block + weekend median) is statistically significant. Robust to day and zone clustering: R1 and R2 also hold.**

Exploratory reading beside C2 (plan Section 7): against the pooled weekly-cycle baseline, which was added on November 21 and is not part of the criteria, the primary model's relative MAE reduction is 7.7% (MAE 3.324 versus 3.601 minutes; difference −0.277, 95% t-interval [−0.304, −0.250], day-cluster interval [−0.324, −0.232]).

## Pre-specified secondary comparison: the month input (plan Section 6.3)

- Boosting, 31 leaves (with month) versus Boosting, without month, both fitted on the primary training set: MAE 3.324 versus 3.320 minutes.
- Paired by trip: mean difference (with month minus without) 0.004 minutes, 95% t-interval [−0.009, 0.017], two-sided p 0.559.
- Clustered by pickup dates: [−0.021, 0.028] (includes zero).
- Pre-specified statement: No significant difference between the primary model and the same model without month on the test month (paired t-test by trip).

## Pairwise paired t-tests among the seven main models (Holm-adjusted)

| Model A | Model B | Mean A minus B (min) | 95% CI | Holm p | Significantly better |
|---|---|---:|---:|---:|---|
| Global median | Route median | 2.142 | [2.092, 2.193] | < 1e-16 | Route median |
| Global median | Route + hour median | 2.147 | [2.095, 2.198] | < 1e-16 | Route + hour median |
| Global median | Route + 3-hour block + weekend median | 2.209 | [2.157, 2.260] | < 1e-16 | Route + 3-hour block + weekend median |
| Global median | Ridge, one-hot inputs | 0.343 | [0.310, 0.375] | < 1e-16 | Ridge, one-hot inputs |
| Global median | Boosting, 15 leaves | 2.641 | [2.591, 2.691] | < 1e-16 | Boosting, 15 leaves |
| Global median | Boosting, 31 leaves | 2.752 | [2.699, 2.805] | < 1e-16 | Boosting, 31 leaves |
| Route median | Route + hour median | 0.004 | [−0.010, 0.019] | 0.545 | neither |
| Route median | Route + 3-hour block + weekend median | 0.067 | [0.052, 0.081] | < 1e-16 | Route + 3-hour block + weekend median |
| Route median | Ridge, one-hot inputs | −1.799 | [−1.852, −1.747] | < 1e-16 | Route median |
| Route median | Boosting, 15 leaves | 0.499 | [0.468, 0.529] | < 1e-16 | Boosting, 15 leaves |
| Route median | Boosting, 31 leaves | 0.610 | [0.578, 0.642] | < 1e-16 | Boosting, 31 leaves |
| Route + hour median | Route + 3-hour block + weekend median | 0.062 | [0.048, 0.076] | < 1e-16 | Route + 3-hour block + weekend median |
| Route + hour median | Ridge, one-hot inputs | −1.804 | [−1.856, −1.752] | < 1e-16 | Route + hour median |
| Route + hour median | Boosting, 15 leaves | 0.494 | [0.464, 0.525] | < 1e-16 | Boosting, 15 leaves |
| Route + hour median | Boosting, 31 leaves | 0.606 | [0.574, 0.637] | < 1e-16 | Boosting, 31 leaves |
| Route + 3-hour block + weekend median | Ridge, one-hot inputs | −1.866 | [−1.918, −1.814] | < 1e-16 | Route + 3-hour block + weekend median |
| Route + 3-hour block + weekend median | Boosting, 15 leaves | 0.432 | [0.402, 0.462] | < 1e-16 | Boosting, 15 leaves |
| Route + 3-hour block + weekend median | Boosting, 31 leaves | 0.543 | [0.513, 0.574] | < 1e-16 | Boosting, 31 leaves |
| Ridge, one-hot inputs | Boosting, 15 leaves | 2.298 | [2.254, 2.342] | < 1e-16 | Boosting, 15 leaves |
| Ridge, one-hot inputs | Boosting, 31 leaves | 2.409 | [2.362, 2.457] | < 1e-16 | Boosting, 31 leaves |
| Boosting, 15 leaves | Boosting, 31 leaves | 0.111 | [0.099, 0.124] | < 1e-16 | Boosting, 31 leaves |

## Robustness family: the 21 pairs with the method of the report's Table 2 (plan Section 6.4)

Paired date bootstrap (10,000 draws, seed 4411025) with two-sided bootstrap p-values, Holm-adjusted, and exact sign tests over dates, Holm-adjusted. "Significantly better" uses the Holm-adjusted bootstrap p-value; the trip-level family above remains the pre-specified one.

| Model A | Model B | Mean A minus B (min) | 95% CI by day | Holm bootstrap p | Dates A lower / B lower | Holm sign-test p | Significantly better |
|---|---|---:|---:|---:|---:|---:|---|
| Global median | Route median | 2.142 | [2.078, 2.206] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Route median |
| Global median | Route + hour median | 2.147 | [2.075, 2.217] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Route + hour median |
| Global median | Route + 3-hour block + weekend median | 2.209 | [2.136, 2.278] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Route + 3-hour block + weekend median |
| Global median | Ridge, one-hot inputs | 0.343 | [0.301, 0.387] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Ridge, one-hot inputs |
| Global median | Boosting, 15 leaves | 2.641 | [2.578, 2.700] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 15 leaves |
| Global median | Boosting, 31 leaves | 2.752 | [2.681, 2.819] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 31 leaves |
| Route median | Route + hour median | 0.004 | [−0.022, 0.030] | 0.750 | 16 / 14 of 30 | 0.856 | neither |
| Route median | Route + 3-hour block + weekend median | 0.067 | [0.033, 0.100] | 0.004 | 9 / 21 of 30 | 0.086 | Route + 3-hour block + weekend median |
| Route median | Ridge, one-hot inputs | −1.799 | [−1.877, −1.723] | 0.004 | 30 / 0 of 30 | 3.9e-08 | Route median |
| Route median | Boosting, 15 leaves | 0.499 | [0.447, 0.554] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 15 leaves |
| Route median | Boosting, 31 leaves | 0.610 | [0.551, 0.672] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 31 leaves |
| Route + hour median | Route + 3-hour block + weekend median | 0.062 | [0.047, 0.078] | 0.004 | 3 / 27 of 30 | 2.5e-05 | Route + 3-hour block + weekend median |
| Route + hour median | Ridge, one-hot inputs | −1.804 | [−1.883, −1.726] | 0.004 | 30 / 0 of 30 | 3.9e-08 | Route + hour median |
| Route + hour median | Boosting, 15 leaves | 0.494 | [0.445, 0.547] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 15 leaves |
| Route + hour median | Boosting, 31 leaves | 0.606 | [0.553, 0.660] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 31 leaves |
| Route + 3-hour block + weekend median | Ridge, one-hot inputs | −1.866 | [−1.941, −1.790] | 0.004 | 30 / 0 of 30 | 3.9e-08 | Route + 3-hour block + weekend median |
| Route + 3-hour block + weekend median | Boosting, 15 leaves | 0.432 | [0.387, 0.482] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 15 leaves |
| Route + 3-hour block + weekend median | Boosting, 31 leaves | 0.543 | [0.498, 0.592] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 31 leaves |
| Ridge, one-hot inputs | Boosting, 15 leaves | 2.298 | [2.245, 2.351] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 15 leaves |
| Ridge, one-hot inputs | Boosting, 31 leaves | 2.409 | [2.351, 2.466] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 31 leaves |
| Boosting, 15 leaves | Boosting, 31 leaves | 0.111 | [0.093, 0.129] | 0.004 | 0 / 30 of 30 | 3.9e-08 | Boosting, 31 leaves |

Pairs whose verdict differs from the trip-level family: none.

## Additional models (secondary and exploratory)

| Model | MAE (min) | 90th pct. abs. error | Peak MAE | Off-peak MAE | Mean signed error |
|---|---:|---:|---:|---:|---:|
| Boosting, without month | 3.320 | 6.932 | 3.448 | 3.243 | −1.088 |
| Route + hour-of-week median (cyclical) | 3.869 | 8.267 | 3.886 | 3.858 | −1.120 |
| Route median x city-wide hour-of-week factor (pooled weekly cycle) | 3.601 | 7.648 | 3.688 | 3.549 | −1.288 |
| Boosting, 31 leaves, January-April training | 3.357 | 6.947 | 3.484 | 3.281 | −0.984 |
| Route + block + weekend median, January-April training | 3.980 | 8.650 | 4.003 | 3.966 | −1.417 |
| Boosting, without month, January-April training | 3.386 | 7.147 | 3.515 | 3.308 | −1.280 |

## Exploratory analyses (reported, never used for selection)

| Comparison | Model MAE | Comparator MAE | Mean difference, 95% CI by trip | 95% CI by day |
|---|---:|---:|---:|---:|
| Full boosting minus Boosting, zones only | 3.324 | 3.729 | −0.405 [−0.431, −0.379] | [−0.465, −0.346] |
| Full boosting minus Boosting, without destination zone | 3.324 | 5.862 | −2.538 [−2.587, −2.488] | [−2.597, −2.481] |
| Full boosting minus Boosting, without pickup zone | 3.324 | 5.747 | −2.422 [−2.471, −2.374] | [−2.481, −2.361] |
| January-April boosting minus January-April baseline | 3.357 | 3.980 | −0.623 [−0.653, −0.593] | [−0.664, −0.582] |
| Primary boosting minus January-April boosting | 3.324 | 3.357 | −0.033 [−0.047, −0.019] | [−0.058, −0.010] |
| January-April boosting (with month) minus January-April boosting without month (F1, reviewer's setting) | 3.357 | 3.386 | −0.029 [−0.037, −0.020] | [−0.044, −0.012] |
| Full boosting minus Route + hour-of-week median (cyclical) | 3.324 | 3.869 | −0.544 [−0.575, −0.514] | [−0.593, −0.500] |
| Route + hour-of-week median (cyclical) minus Route + 3-hour block + weekend median | 3.869 | 3.868 | 0.001 [−0.000, 0.002] | [−0.000, 0.002] |
| Full boosting minus Route median x city-wide hour-of-week factor (pooled weekly cycle) | 3.324 | 3.601 | −0.277 [−0.304, −0.250] | [−0.324, −0.232] |
| Route median x city-wide hour-of-week factor (pooled weekly cycle) minus Route + 3-hour block + weekend median | 3.601 | 3.868 | −0.267 [−0.287, −0.246] | [−0.305, −0.228] |
| Route median x city-wide hour-of-week factor (pooled weekly cycle) minus Route median | 3.601 | 3.934 | −0.333 [−0.352, −0.314] | [−0.392, −0.272] |

Cyclical baseline levels used: route_block_weekend 10,142, route 9,671, route_block 4,254, global 664, route_hour_of_week 269.

Pooled weekly factor: estimated from 124,989 training trips; 168 of 168 hour-of-week slots have at least 10 training trips (fewest 23, median 830.5, most 1,657); factors range from 0.608 to 1.241. Base level in the test sample: route 24,336, global 664.

### Learning curve (primary model configuration and primary comparator on nested subsets)

| Share of primary rows | Training rows | Boosting MAE, mean [min, max] | Comparator MAE, mean [min, max] | Mean difference (min) |
|---|---:|---:|---:|---:|
| 1/4 | 31,247 | 3.543 [3.519, 3.578] | 4.519 [4.506, 4.526] | −0.976 |
| 1/2 | 62,494 | 3.423 [3.415, 3.429] | 4.164 [4.157, 4.172] | −0.741 |
| 1/1 | 124,989 | 3.324 [3.324, 3.324] | 3.868 [3.868, 3.868] | −0.543 |

Ranges are over the three subsample seeds (441, 442, 443), not confidence intervals; the 1/1 row is the primary fit itself.

Month diagnostic: replacing the test month value 6 by the latest training month 5 leaves every primary prediction unchanged.

Code checks: cyclical_equals_comparator_outside_hour_of_week_cells passed, learning_curve_subsets_nested_within_primary_rows passed, pooled_weekly_equals_route_median_times_factor passed.

