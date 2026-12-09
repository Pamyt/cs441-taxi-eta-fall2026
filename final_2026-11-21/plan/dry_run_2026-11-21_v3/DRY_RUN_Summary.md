# DRY RUN - CS441 taxi final evaluation pipeline

> **DRY RUN - May 2025 development data stand in for the June 2025 test month. These are development numbers, not test results. No June 2025 data were read.**

Created 2026-11-21T22:07:49.826556+00:00 (UTC). Plan SHA-256 at run time: `0a0e808cac770b4a919d93437b7d00ad9c7c69c927d3e251f2e3c70f241c3476`. Script SHA-256: `e745e9e13c4fcd2a529f543ec4c621b32be07f1820b5b191afcf992c0375fad8`.

## Gates

| Check | Result |
|---|---|
| Library versions equal development | passed |
| Development inputs match recorded SHA-256 | passed |
| Stored development predictions reproduced exactly (17 fits: 7 main models, 4 feature controls, 6 learning-curve subsets; subset row IDs equal) | passed |
| Final (June) training-set sizes equal the plan, from the development samples | passed |
| Stand-in test file (May 2025 raw) matches development/source_manifest.json | passed |
| FROZEN.json | absent; final mode would refuse |

## Training sets

- Primary (expanding window): pickup months 2025-01, 2025-02, 2025-03, 2025-04; 100,000 candidate rows, 4 removed because the drop-off was at or after 2025-05-01T00:00:00, 99,996 used.
- Anchor (January-April): pickup months 2025-01, 2025-02, 2025-03, 2025-04; 100,000 candidate rows, 4 removed because the drop-off was at or after 2025-05-01T00:00:00, 99,996 used.
- Learning-curve subsets of the primary rows: 1/4 = 24,999 rows, 1/2 = 49,998 rows, 1/1 = 99,996 rows.

With May standing in for June, the months before the test month are January-April, so the primary and anchor training sets coincide here. In the final run they differ (January-May versus January-April).

The final (June) training sets, computed here from the development samples only, equal the sizes written into the plan: primary 124,989 rows (11 removed by the cutoff), anchor 100,000 rows, learning-curve subsets 1/4 = 31,247 rows, 1/2 = 62,494 rows.

Test sample: 25,000 trips on 31 pickup dates from 64 pickup zones; 117 trips on routes unseen in training; 5 duplicated trip keys.

## Main comparison (all models scored on the same trips)

| Model | MAE (min) | 90th pct. abs. error | Peak MAE | Off-peak MAE | Mean signed error | Boosting-31 minus model, 95% CI by trip | 95% CI by day |
|---|---:|---:|---:|---:|---:|---:|---:|
| Global median | 6.477 | 14.200 | 6.783 | 6.286 | −2.945 | −2.814 [−2.867, −2.761] | [−2.894, −2.727] |
| Route median | 4.369 | 9.842 | 4.531 | 4.268 | −2.170 | −0.707 [−0.737, −0.677] | [−0.767, −0.643] |
| Route + hour median | 4.358 | 9.717 | 4.523 | 4.255 | −2.035 | −0.696 [−0.726, −0.665] | [−0.744, −0.645] |
| Route + 3-hour block + weekend median | 4.303 | 9.559 | 4.494 | 4.185 | −1.978 | −0.641 [−0.671, −0.611] | [−0.681, −0.598] |
| Ridge, one-hot inputs | 6.039 | 12.527 | 6.319 | 5.864 | −1.446 | −2.376 [−2.425, −2.328] | [−2.443, −2.308] |
| Boosting, 15 leaves | 3.738 | 8.120 | 3.993 | 3.580 | −1.540 | −0.076 [−0.086, −0.065] | [−0.093, −0.059] |
| Boosting, 31 leaves | 3.662 | 7.944 | 3.898 | 3.515 | −1.512 | reference | reference |

Peak hours are 07:00-09:59 and 16:00-19:59 on all days. A negative difference favors the boosting model. Mean signed error is prediction minus actual; a negative value means trips took longer than predicted on average.

## Primary comparison: boosting (31 leaves) versus route + 3-hour block + weekend median

- MAE 3.662 versus 4.303 minutes; relative reduction 14.9%.
- Paired by trip (primary test): mean difference −0.641 minutes, 95% t-interval [−0.671, −0.611], two-sided p < 1e-16 (n = 25,000).
- Trip bootstrap (10,000 draws): difference [−0.670, −0.612]; relative reduction [14.3%, 15.5%].
- Clustered by pickup dates (R1), 31 clusters: difference [−0.681, −0.598]; relative reduction [14.1%, 15.7%]; boosting has the lower error in 31 of 31 clusters and the higher error in 0 (two-sided sign test p 9.3e-10).
- Clustered by pickup zones (R2), 64 clusters: difference [−0.736, −0.570]; relative reduction [13.5%, 16.6%]; boosting has the lower error in 63 of 64 clusters and the higher error in 1 (two-sided sign test p < 1e-16).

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

Exploratory reading beside C2 (plan Section 7): against the pooled weekly-cycle baseline, which was added on November 21 and is not part of the criteria, the primary model's relative MAE reduction is 8.4% (MAE 3.662 versus 4.000 minutes; difference −0.337, 95% t-interval [−0.364, −0.311], day-cluster interval [−0.367, −0.308]).

## Pre-specified secondary comparison: the month input (plan Section 6.3)

- Boosting, 31 leaves (with month) versus Boosting, without month, both fitted on the primary training set: MAE 3.662 versus 3.708 minutes.
- Paired by trip: mean difference (with month minus without) −0.046 minutes, 95% t-interval [−0.055, −0.038], two-sided p < 1e-16.
- Clustered by pickup dates: [−0.062, −0.028] (excludes zero).
- Pre-specified statement: The month input helped on the test month: the primary model has a significantly lower MAE than the same model without month (paired t-test by trip).

## Pairwise paired t-tests among the seven main models (Holm-adjusted)

| Model A | Model B | Mean A minus B (min) | 95% CI | Holm p | Significantly better |
|---|---|---:|---:|---:|---|
| Global median | Route median | 2.108 | [2.057, 2.158] | < 1e-16 | Route median |
| Global median | Route + hour median | 2.119 | [2.067, 2.171] | < 1e-16 | Route + hour median |
| Global median | Route + 3-hour block + weekend median | 2.173 | [2.122, 2.225] | < 1e-16 | Route + 3-hour block + weekend median |
| Global median | Ridge, one-hot inputs | 0.438 | [0.407, 0.469] | < 1e-16 | Ridge, one-hot inputs |
| Global median | Boosting, 15 leaves | 2.739 | [2.688, 2.790] | < 1e-16 | Boosting, 15 leaves |
| Global median | Boosting, 31 leaves | 2.814 | [2.761, 2.867] | < 1e-16 | Boosting, 31 leaves |
| Route median | Route + hour median | 0.011 | [−0.002, 0.024] | 0.087 | neither |
| Route median | Route + 3-hour block + weekend median | 0.066 | [0.053, 0.079] | < 1e-16 | Route + 3-hour block + weekend median |
| Route median | Ridge, one-hot inputs | −1.670 | [−1.722, −1.617] | < 1e-16 | Route median |
| Route median | Boosting, 15 leaves | 0.631 | [0.601, 0.661] | < 1e-16 | Boosting, 15 leaves |
| Route median | Boosting, 31 leaves | 0.707 | [0.677, 0.737] | < 1e-16 | Boosting, 31 leaves |
| Route + hour median | Route + 3-hour block + weekend median | 0.055 | [0.041, 0.068] | 8.9e-16 | Route + 3-hour block + weekend median |
| Route + hour median | Ridge, one-hot inputs | −1.681 | [−1.734, −1.628] | < 1e-16 | Route + hour median |
| Route + hour median | Boosting, 15 leaves | 0.620 | [0.589, 0.650] | < 1e-16 | Boosting, 15 leaves |
| Route + hour median | Boosting, 31 leaves | 0.696 | [0.665, 0.726] | < 1e-16 | Boosting, 31 leaves |
| Route + 3-hour block + weekend median | Ridge, one-hot inputs | −1.735 | [−1.788, −1.683] | < 1e-16 | Route + 3-hour block + weekend median |
| Route + 3-hour block + weekend median | Boosting, 15 leaves | 0.565 | [0.535, 0.595] | < 1e-16 | Boosting, 15 leaves |
| Route + 3-hour block + weekend median | Boosting, 31 leaves | 0.641 | [0.611, 0.671] | < 1e-16 | Boosting, 31 leaves |
| Ridge, one-hot inputs | Boosting, 15 leaves | 2.301 | [2.254, 2.347] | < 1e-16 | Boosting, 15 leaves |
| Ridge, one-hot inputs | Boosting, 31 leaves | 2.376 | [2.328, 2.425] | < 1e-16 | Boosting, 31 leaves |
| Boosting, 15 leaves | Boosting, 31 leaves | 0.076 | [0.065, 0.086] | < 1e-16 | Boosting, 31 leaves |

## Robustness family: the 21 pairs with the method of the report's Table 2 (plan Section 6.4)

Paired date bootstrap (10,000 draws, seed 4411025) with two-sided bootstrap p-values, Holm-adjusted, and exact sign tests over dates, Holm-adjusted. "Significantly better" uses the Holm-adjusted bootstrap p-value; the trip-level family above remains the pre-specified one.

| Model A | Model B | Mean A minus B (min) | 95% CI by day | Holm bootstrap p | Dates A lower / B lower | Holm sign-test p | Significantly better |
|---|---|---:|---:|---:|---:|---:|---|
| Global median | Route median | 2.108 | [2.042, 2.172] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Route median |
| Global median | Route + hour median | 2.119 | [2.052, 2.184] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Route + hour median |
| Global median | Route + 3-hour block + weekend median | 2.173 | [2.107, 2.236] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Route + 3-hour block + weekend median |
| Global median | Ridge, one-hot inputs | 0.438 | [0.388, 0.487] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Ridge, one-hot inputs |
| Global median | Boosting, 15 leaves | 2.739 | [2.656, 2.815] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 15 leaves |
| Global median | Boosting, 31 leaves | 2.814 | [2.727, 2.894] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 31 leaves |
| Route median | Route + hour median | 0.011 | [−0.015, 0.037] | 0.401 | 14 / 17 of 31 | 0.720 | neither |
| Route median | Route + 3-hour block + weekend median | 0.066 | [0.033, 0.097] | 0.004 | 9 / 22 of 31 | 0.059 | Route + 3-hour block + weekend median |
| Route median | Ridge, one-hot inputs | −1.670 | [−1.750, −1.588] | 0.004 | 31 / 0 of 31 | 2.0e-08 | Route median |
| Route median | Boosting, 15 leaves | 0.631 | [0.575, 0.683] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 15 leaves |
| Route median | Boosting, 31 leaves | 0.707 | [0.643, 0.767] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 31 leaves |
| Route + hour median | Route + 3-hour block + weekend median | 0.055 | [0.039, 0.071] | 0.004 | 4 / 27 of 31 | 1.0e-04 | Route + 3-hour block + weekend median |
| Route + hour median | Ridge, one-hot inputs | −1.681 | [−1.751, −1.605] | 0.004 | 31 / 0 of 31 | 2.0e-08 | Route + hour median |
| Route + hour median | Boosting, 15 leaves | 0.620 | [0.575, 0.662] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 15 leaves |
| Route + hour median | Boosting, 31 leaves | 0.696 | [0.645, 0.744] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 31 leaves |
| Route + 3-hour block + weekend median | Ridge, one-hot inputs | −1.735 | [−1.800, −1.667] | 0.004 | 31 / 0 of 31 | 2.0e-08 | Route + 3-hour block + weekend median |
| Route + 3-hour block + weekend median | Boosting, 15 leaves | 0.565 | [0.526, 0.602] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 15 leaves |
| Route + 3-hour block + weekend median | Boosting, 31 leaves | 0.641 | [0.598, 0.681] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 31 leaves |
| Ridge, one-hot inputs | Boosting, 15 leaves | 2.301 | [2.231, 2.368] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 15 leaves |
| Ridge, one-hot inputs | Boosting, 31 leaves | 2.376 | [2.308, 2.443] | 0.004 | 0 / 31 of 31 | 2.0e-08 | Boosting, 31 leaves |
| Boosting, 15 leaves | Boosting, 31 leaves | 0.076 | [0.059, 0.093] | 0.004 | 3 / 28 of 31 | 1.9e-05 | Boosting, 31 leaves |

Pairs whose verdict differs from the trip-level family: none.

## Additional models (secondary and exploratory)

| Model | MAE (min) | 90th pct. abs. error | Peak MAE | Off-peak MAE | Mean signed error |
|---|---:|---:|---:|---:|---:|
| Boosting, without month | 3.708 | 8.125 | 3.941 | 3.563 | −1.793 |
| Route + hour-of-week median (cyclical) | 4.303 | 9.567 | 4.493 | 4.184 | −1.975 |
| Route median x city-wide hour-of-week factor (pooled weekly cycle) | 4.000 | 8.882 | 4.217 | 3.864 | −2.031 |
| Boosting, 31 leaves, January-April training | 3.662 | 7.944 | 3.898 | 3.515 | −1.512 |
| Route + block + weekend median, January-April training | 4.303 | 9.559 | 4.494 | 4.185 | −1.978 |
| Boosting, without month, January-April training | 3.708 | 8.125 | 3.941 | 3.563 | −1.793 |

## Exploratory analyses (reported, never used for selection)

| Comparison | Model MAE | Comparator MAE | Mean difference, 95% CI by trip | 95% CI by day |
|---|---:|---:|---:|---:|
| Full boosting minus Boosting, zones only | 3.662 | 4.107 | −0.444 [−0.467, −0.422] | [−0.515, −0.370] |
| Full boosting minus Boosting, without destination zone | 3.662 | 6.156 | −2.493 [−2.544, −2.443] | [−2.558, −2.427] |
| Full boosting minus Boosting, without pickup zone | 3.662 | 6.083 | −2.421 [−2.470, −2.371] | [−2.486, −2.353] |
| January-April boosting minus January-April baseline | 3.662 | 4.303 | −0.641 [−0.671, −0.611] | [−0.681, −0.598] |
| Primary boosting minus January-April boosting | 3.662 | 3.662 | 0.000 [0.000, 0.000] | [0.000, 0.000] |
| January-April boosting (with month) minus January-April boosting without month (F1, reviewer's setting) | 3.662 | 3.708 | −0.046 [−0.055, −0.038] | [−0.062, −0.028] |
| Full boosting minus Route + hour-of-week median (cyclical) | 3.662 | 4.303 | −0.640 [−0.670, −0.611] | [−0.681, −0.597] |
| Route + hour-of-week median (cyclical) minus Route + 3-hour block + weekend median | 4.303 | 4.303 | −0.001 [−0.002, 0.001] | [−0.002, 0.001] |
| Full boosting minus Route median x city-wide hour-of-week factor (pooled weekly cycle) | 3.662 | 4.000 | −0.337 [−0.364, −0.311] | [−0.367, −0.308] |
| Route median x city-wide hour-of-week factor (pooled weekly cycle) minus Route + 3-hour block + weekend median | 4.000 | 4.303 | −0.304 [−0.323, −0.284] | [−0.351, −0.255] |
| Route median x city-wide hour-of-week factor (pooled weekly cycle) minus Route median | 4.000 | 4.369 | −0.369 [−0.387, −0.352] | [−0.439, −0.300] |

Cyclical baseline levels used: route 11,100, route_block_weekend 8,621, route_block 4,174, global 900, route_hour_of_week 205.

Pooled weekly factor: estimated from 99,996 training trips; 168 of 168 hour-of-week slots have at least 10 training trips (fewest 13, median 656.0, most 1,301); factors range from 0.626 to 1.230. Base level in the test sample: route 24,100, global 900.

### Learning curve (primary model configuration and primary comparator on nested subsets)

| Share of primary rows | Training rows | Boosting MAE, mean [min, max] | Comparator MAE, mean [min, max] | Mean difference (min) |
|---|---:|---:|---:|---:|
| 1/4 | 24,999 | 3.867 [3.856, 3.874] | 5.071 [5.068, 5.075] | −1.205 |
| 1/2 | 49,998 | 3.758 [3.738, 3.786] | 4.651 [4.642, 4.659] | −0.893 |
| 1/1 | 99,996 | 3.662 [3.662, 3.662] | 4.303 [4.303, 4.303] | −0.641 |

Ranges are over the three subsample seeds (441, 442, 443), not confidence intervals; the 1/1 row is the primary fit itself.

Month diagnostic: replacing the test month value 5 by the latest training month 4 leaves every primary prediction unchanged.

Code checks: cyclical_equals_comparator_outside_hour_of_week_cells passed, learning_curve_subsets_nested_within_primary_rows passed, pooled_weekly_equals_route_median_times_factor passed.

## Dry-run cross-checks against stored development results

All passed: yes. Reference: rolling_validation_2026-11-09/Results.json fold 2025-05, Fold_Predictions.parquet, development/development_summary.json, development/sample_2025_05.parquet, final_report_draft_2026-11-16/report/generated/pairwise_tests_may.csv.

| Check | Value |
|---|---|
| resampled_may_equals_saved_development_sample | yes |
| raw_rows_equal_development_summary | yes |
| eligible_rows_equal_development_summary | yes |
| training_rows_equal_rolling_fold | yes |
| purged_rows_equal_rolling_fold | yes |
| max_abs_booster_prediction_difference_vs_rolling_fold | 0.0 |
| max_abs_baseline_prediction_difference_vs_rolling_fold | 0.0 |
| baseline_levels_equal_rolling_fold | yes |
| booster_mae_equals_rolling_fold | yes |
| baseline_mae_equals_rolling_fold | yes |
| difference_equals_rolling_fold | yes |
| p90_errors_equal_rolling_fold | yes |
| day_interval_equals_rolling_fold | yes |
| fallback_counts_equal_rolling_fold | yes |
| unseen_routes_equal_rolling_fold | yes |
| code_check_cyclical_equals_comparator_outside_hour_of_week_cells | yes |
| code_check_learning_curve_subsets_nested_within_primary_rows | yes |
| code_check_pooled_weekly_equals_route_median_times_factor | yes |
| code_check_anchor_booster_equals_primary_booster_when_sets_coincide | yes |
| code_check_anchor_no_month_equals_no_month_when_sets_coincide | yes |
| table2_method_reproduces_report_pairwise_tests_on_may | yes |

Final-mode gate in this folder: final mode refuses. Reason: FROZEN.json not found: the plan has not been frozen. Freezing is a separate, recorded step (README.md, section "Freezing and running").

