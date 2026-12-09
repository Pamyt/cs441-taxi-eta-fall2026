# CS441 Final Project | Final evaluation plan

Pre-Trip Taxi Travel Time Estimation in Manhattan. Individual project.

Jinwu Hu (jinwuhu2) | November 21, 2026 (revision of the November 16 draft after the staff feedback, revised again on November 21 after the plan review)

Status: FROZEN on 2026-11-21 at 16:09 CST (22:09 UTC), by a Claude Code agent in a workflow run from the student's Claude Code session, after the staff feedback and the plan review and before any June 2025 trip record was read. Revised on November 21, 2026 after the staff feedback on the proposal was read (Section 9) and again after the plan review (Section 12, part B). FROZEN.json records the freeze (Section 8).

## 1. Purpose and ground rules

This plan fixes every choice in the single held-out evaluation before any June 2025 trip record is read: test data, training rows, models, metrics, statistical tests, decision rules and outputs. Paths beginning with `taxi/` are relative to the `CS441/Final_Project/` folder. This plan, its script and its dry runs are in `CS441/Final_Project/final_2026-11-21/plan/`.

- **June 2025 is the final test month, and no June trip record has been read.** The June file was downloaded on 2026-11-21 at about 07:59 CST, before this plan was frozen. Section 2 records this departure from the November 16 draft, which planned to download June only after freezing, and describes how the file's integrity is checked. Development followed the rule written into `taxi/development/plan.json` before any model was fit: "Choose lowest May validation MAE; do not access June until the full configuration is frozen." The submitted proposal (item 4b) commits to a separate 25,000-trip June sample drawn with the same eligibility rules and sampling procedure as development.
- **Nothing is tuned on June.** Every model and model setting below was fixed during development (October 24 to November 9, 2026). The additions made after the staff feedback (Section 9) and after the plan review (Section 12, part B) were fixed on November 21 from the feedback, the review and the development data alone. The success thresholds come from the proposal submitted on October 31, and this plan fixes the statistical analysis. June is read once, by the final run.
- **Every pre-specified number is reported, whether favorable or not.** No secondary or exploratory analysis replaces the primary result.
- **The plan is enforced in code.** `run_final_evaluation.py` implements this plan. In final mode it refuses to run unless `FROZEN.json` holds the SHA-256 of this file and of the script, the first status line of this file starts with "Status: FROZEN", and the copy of the June file matches both `Test_Source_Record.json` and the size and SHA-256 recorded at download; it also refuses once a completed final run exists. The script never downloads anything and blocks network connections in its own process.

## 2. Test data: June 2025

| Item | Value |
|---|---|
| File | `yellow_tripdata_2025-06.parquet` (NYC TLC yellow-taxi trip records, June 2025) |
| Official URL | https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-06.parquet. This is the pattern `run_development.py` used for the January to May files, applied to month 06. |
| Source page | https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page |
| Downloaded | 2026-11-21 at about 07:59 CST, with the student's approval in chat, before this plan was frozen |
| Sealed file | `final_test_data_2026-11-21/yellow_tripdata_2025-06.parquet`, read-only (mode 444), with `README_SEALED.txt` beside it |
| Size | 73,542,954 bytes, recorded at download (equal to the server's Content-Length according to `README_SEALED.txt`) |
| SHA-256 | `1bea7f5b09c744414451fa7fef09fbc5a393ffb1621c859be6ba0df23a14e1b6`, recorded at download |
| Path read by the final run | `final_2026-11-21/plan/test_data/yellow_tripdata_2025-06.parquet`, a byte copy of the sealed file, made only after freezing (Section 8). `taxi/` stays unchanged. |
| Zone lookup | Already on disk: `taxi/data/raw/taxi_zone_lookup.csv`, SHA-256 `1a99e105…c8ed`, as recorded in `source_manifest.json`. It is not downloaded again. |

**Download before freezing.** The November 16 draft planned the order "freeze, download, record, run". The June file was instead downloaded on 2026-11-21 at about 07:59 CST, before this revision was written and before freezing. According to `README_SEALED.txt` and the record of the workflow that prepared this revision, the file has not been opened, read, sampled or summarized since; only its byte size and SHA-256 were computed at download. This revision inspected only the file's metadata (size 73,542,954 bytes, permissions r--r--r--), never its contents. Every decision in Section 9 rests on the staff feedback and on development data. The proposal's commitment (item 4b) that June "will be accessed only after the model, features, and evaluation procedure are frozen" is kept in the sense that no June record is read before freezing; the early download itself is a departure from the draft's order and is reported here and in the final report.

**Integrity checks.** The size and SHA-256 recorded at download are written into this plan and into the script (`TEST_FILE_DOWNLOAD_RECORD`), so freezing fixes them before any June record can be read. Then:

1. `freeze` reads only the sealed file's metadata (presence, size, permissions) and records it in `FROZEN.json`. It refuses if the sealed file is missing or its size differs from the download record, and it refuses if a copy already exists in `test_data/` (the only exception is a re-freeze after a technical failure, Section 7).
2. After freezing, the sealed file is copied byte for byte into `test_data/` (README.md gives the command).
3. `record-test-source` hashes the copy (bytes only; no record is parsed) and refuses unless the size and SHA-256 equal the download record. Only then does it write `Test_Source_Record.json`, which records the freeze it follows.
4. `final` hashes the copy again and refuses, before any record is read, unless it matches both `Test_Source_Record.json` and the download record, and unless that record was written after the freeze that `FROZEN.json` names.

A file that differs is never read; the mismatch is reported instead.

**If the sealed bytes cannot be retrieved.** If the copy into `test_data/` fails, or its size or SHA-256 differs from the download record, the run stops: no June record is read, nothing further is attempted, and the problem is reported to the student. A file downloaded again from the TLC is not the recorded file. It may be used only with the student's approval, as a labeled deviation, with its own size and SHA-256 recorded beside the original record; the result is then reported as obtained on that substitute file. Before the copy, at least 1 GB of disk space is kept free (the copy is 73.5 MB).

**Storage note.** On 2026-11-21 the computer's disk was full, and macOS had moved the contents of most project files to iCloud Drive, the sealed June file among them: its file metadata marks it as stored in the cloud ("dataless"). Copying it into `test_data/` after freezing brings the bytes back, and the hash check of step 3 confirms that they are the bytes recorded at download.

**Eligibility (identical to development).** A trip is eligible when:

1. All four source fields are present: `tpep_pickup_datetime`, `tpep_dropoff_datetime`, `PULocationID` and `DOLocationID`.
2. Both zones are in Manhattan according to the official zone lookup (69 location IDs with Borough = Manhattan).
3. The pickup timestamp falls in June 2025.
4. The duration (drop-off minus pickup) is finite, greater than 0 and at most 180 minutes.

**Sampling (identical to development).** The test sample has 25,000 eligible trips. The script reads the four source columns in batches of 150,000 rows. It gives every eligible row a uniform random priority from a generator seeded with 44100 + month, which is 44106 for June, keeps the 25,000 smallest priorities and sorts them by pickup time. This is the `sample_month` procedure of `run_development.py`, and the script reuses it line for line.

**Target and inputs.** The target is duration in minutes. The inputs are the pickup zone, the drop-off zone (a proxy for the destination a rider would enter before departure), and the pickup hour, weekday and month. Distance, fares, tips, payment and the drop-off time itself are never inputs.

## 3. Training data

No new training data are collected. All training rows come from the five saved development samples (`taxi/development/sample_2025_01.parquet` to `sample_2025_05.parquet`, 25,000 eligible trips per month, same rules and seeds as above). Their SHA-256 values are checked against `taxi/contrasts_2026-10-25/plan.json`.

**Label cutoff.** This rule comes from the November 9 rolling validation. A training trip must have ended before the first instant of the test month (2025-06-01 00:00), so its duration would have been known when the test month began.

| Training set | Pickup months | Candidate rows | Removed by cutoff | Rows used | Fitted models |
|---|---|---:|---:|---:|---|
| Primary (expanding window) | January to May 2025 | 125,000 | 11 (all May) | 124,989 | The seven main models, the no-month model (Section 6.3), the two cyclical baselines and three feature controls |
| Anchor (exploratory) | January to April 2025 | 100,000 | 0 | 100,000 | Boosting (31 leaves), the route + 3-hour block + weekend median and boosting without month |
| Learning-curve subsets (exploratory) | January to May 2025 | 124,989 | – | 31,247 (1/4) and 62,494 (1/2), three seeds each | The primary model configuration and the primary comparator |

Source: `Training_Set_Preview.json`, computed by `run_final_evaluation.py preview` from the development samples only. The dry run repeats this computation and checks it against the sizes written into the script.

**Difference from the proposal.** The proposal (item 4a) described a training sample of 25,000 eligible trips from each of January to April 2025 and a separate May sample for validation; it did not say whether the final model would be refitted before the test, and the staff feedback assumed January to April training. The January to May fit with the label cutoff was chosen on November 16, before the feedback was read, for the reasons below. The proposal's exact configuration (January to April) is the anchor set, and its June results are reported in full (Section 6.5). The final report states this difference in the same words.

**Decision on the training window (resolved on November 21).** The primary set is the January to May expanding window with the label cutoff, as in the November 16 draft:

1. It is the fifth fold of the expanding-window procedure that was already run, with identical settings, on February, March, April and May (`taxi/rolling_validation_2026-11-09/Results.json`). The final run therefore tests a validated procedure, not a new one.
2. It uses the most recent month, as a deployed estimator would.
3. In every rolling fold the evaluated month directly followed the last training month, as June follows May here. This also bears on the reviewer's month question (Section 9): with May in training, no calendar month lies between the training data and the test month.

The anchor set is the exact training set of the model selected on May (`taxi/development/development_summary.json`). Its June result shows how the selected fit transfers across a one-month gap. It is also the setting of the reviewer's month question (F1): January to April training with month as an input, tested on a month that never occurs in training. The anchor boosting model is therefore also compared with the same model without month, fitted on the anchor set (Section 6.5). All anchor results are reported as exploratory.

**Learning-curve subsets (added on November 21).** For each seed 441, 442 and 443, one random permutation of each pickup month's primary rows is drawn (months in calendar order, one generator per seed). The 1/4 subset takes the first quarter of every month's permutation and the 1/2 subset the first half, rounded down. The 1/4 subset therefore lies inside the 1/2 subset, and both keep the month balance of the primary set. The 1/4 subset has 31,247 rows (6,250 from each of January to April and 6,247 from May), and the 1/2 subset has 62,494 rows (12,500 per month and 12,494 from May). The full set (1/1) is the primary fit itself. This is the procedure of the October 25 learning curve (`contrasts_2026-10-25/plan.json`, `size_plan`). Applied to the original 100,000 January to April rows, the script's subset code reproduces the stored October 25 row IDs and predictions exactly, and the script checks this before it opens the test file.

## 4. Models and baselines (settings fixed in development; the additions of November 21 are marked)

| Name in outputs | Role | Definition |
|---|---|---|
| `global_median` | Baseline | Median training duration |
| `route_median` | Baseline | Median for the (pickup zone, drop-off zone) route with at least 5 training trips; otherwise the global median |
| `route_hour_median` | Baseline | Route by pickup-hour median with at least 5 trips, then the route median (at least 5), then the global median |
| `route_block_weekend_median` | **Primary comparator** | Route by 3-hour block by weekend median with at least 10 trips, then route by block (at least 10), then route (at least 5), then the global median. This was the strongest of the four development baselines on May validation (MAE 4.303 minutes, `contrasts_2026-10-25/summary.json`), and it is the baseline the proposal's 10% target refers to. |
| `ridge` | Learned | One-hot encoding of the five inputs (unknown categories ignored), ridge regression with alpha = 1 and the lsqr solver |
| `boosting_leaves15` | Learned | Same as the primary model, with 15 leaves |
| `boosting_leaves31` | **Primary model** | scikit-learn `HistGradientBoostingRegressor` with absolute-error loss, 31 leaves, 250 iterations, learning rate 0.1, no early stopping and random state 441. Zone IDs are categorical; hour, weekday and month are numeric. It was selected by the lowest May validation MAE (3.648 minutes, `development_summary.json`). |
| `no_month` | **Secondary comparison** (Section 6.3) | The primary model without the month input (pickup zone, drop-off zone, hour and weekday), same settings, fitted on the primary training set. It is the no-month feature control of October 25. |
| `route_hour_of_week_median` | Exploratory cyclical baseline, route-specific weekly profile (Section 6.5) | Route by hour-of-week median (168 weekly slots, weekday × 24 + hour) with at least 10 training trips; otherwise the primary comparator's chain: route by 3-hour block by weekend (at least 10), route by block (at least 10), route (at least 5), global median. Added on November 21 in answer to the staff suggestion. The thresholds are copied from the primary comparator, not tuned. |
| `route_median_weekly_factor` | Exploratory cyclical baseline, pooled weekly cycle (Section 6.5) | The route median baseline (route with at least 5 training trips, otherwise the global median) multiplied by a city-wide factor for the trip's hour of the week (168 slots). The factor of a slot is the median, over all training trips in that slot, of the trip's duration divided by its own route-median prediction; a slot with fewer than 10 training trips would use factor 1. Every trip uses the factor, so the weekly cycle is pooled across all routes. Added on November 21 after the plan review, from training data only; the threshold of 10 is copied from the comparator. |
| `anchor_no_month` | Exploratory (Section 6.5) | The no-month model fitted on the anchor (January to April) set: the reviewer's setting of question F1. |

The "seven main models" are the first seven rows. The 21 pairwise tests of Section 6.4 involve only these.

**Feature controls (exploratory).** These are the primary model retrained on the primary set with (a) the two zones only, (b) no destination zone and (c) no pickup zone, as in the October 25 contrasts. The fourth October 25 control, (d) no month, is now the pre-specified secondary comparison (Section 6.3).

**Why SARIMA itself is not fitted, and what is done instead.** SARIMA models one regularly spaced time series from its own past values and from seasonal lags. Three properties of this task do not fit that form:

1. Each prediction is for one trip, and the route carries most of the signal: on May, removing either zone raised the boosting MAE from 3.648 to about 6.1 minutes (October 25 feature controls). A single city-wide series of hourly mean durations would ignore the route. Route-level hourly series would be almost empty: the primary training set has 124,989 trips on 3,510 distinct routes, a median of 15 trips per route (the busiest route has 1,051), spread over 3,624 calendar hours from January to May (`Training_Set_Preview.json`).
2. The test is a forecast of a whole month from a fixed origin, because no June duration may be used before it is predicted. The autoregressive and moving-average terms then have no recent observations, and a SARIMA forecast up to 720 hours ahead reduces to its estimated seasonal pattern and level.
3. SARIMA forecasts the conditional mean of a series, while the metric is the absolute error of individual trips.

The cyclical structure that SARIMA would capture, the daily and weekly cycle with a period of 168 hours, enters the evaluation in three ways instead:

1. The boosting model receives the pickup hour and weekday of every trip, so it can learn route-specific daily and weekly patterns and share them across routes.
2. The route-specific weekly profile (`route_hour_of_week_median`) uses the route's median for the same hour of the week wherever at least 10 training trips support it and falls back to the primary comparator elsewhere. In the primary training set only 157 of the 83,884 occupied route by hour-of-week cells reach that support, and they hold 1,954 of the 124,989 training trips (`Training_Set_Preview.json`). By construction this baseline therefore equals the comparator on almost every trip: in the dry run of the earlier November 21 draft its hour-of-week level was used for 205 of the 25,000 May trips, so on the other 24,795 trips (99.2%) it gave the comparator's prediction (`dry_run_2026-11-21/DRY_RUN_Summary.md`). Its difference from the comparator describes only the busiest routes, and a null result for it cannot be read as evidence about weekly cycles in general. The report must say so.
3. The pooled weekly cycle (`route_median_weekly_factor`) answers F2 for every trip. It is a multiplicative seasonal index in the sense of classical seasonal decomposition: one city-wide factor per hour of the week, estimated from all training trips and applied to the route median. Its comparison with the route median, which is the same base without the factor, isolates the weekly cycle. Its comparisons with the primary comparator and with the primary model place it among the other methods. In the primary training set each of the 168 slots holds at least 23 training trips (median 830.5; `Training_Set_Preview.json`), so every slot receives its own factor.

The sparsity in item 2 is a property of the training data, computed before any June record was read: a separate weekly profile for each route cannot be estimated from this training set except on the busiest routes, while a pooled profile and the boosting model share weekly patterns across routes.

**Shared settings.** Learned-model predictions are clipped at zero. All medians, factors and support counts use training rows only. The runtime is pinned to numpy 2.2.6, pandas 2.2.3, pyarrow 21.0.0, scikit-learn 1.7.2, scipy 1.18.1 (all p-values and sign tests) and threadpoolctl 3.7.0 (the thread limit), with two numerical threads, and the script refuses any other version. Before it opens the June file, the script refits on the original January to April sample the seven main models, the four feature controls (including the no-month model) and the six October 25 learning-curve fits. Their May predictions must reproduce the stored development predictions to within 1e-9 minutes, and the learning-curve training rows must equal the stored row IDs, or the run stops.

**Known property.** Month is a numeric input, and June (month 6) never occurs in training. A diagnostic reports how much the primary predictions change when June's month value is replaced by the latest training month (5). The secondary comparison of Section 6.3 tests whether the month input helps or hurts on June, and the anchor no-month fit (Section 6.5) repeats the comparison in the reviewer's setting, January to April training.

## 5. Metrics

**Primary metric.** The primary metric is mean absolute error (MAE) in minutes on the 25,000 June test trips. Every model is scored on the same trips.

**Secondary metrics (proposal item 3e):**

- The relative MAE reduction against the primary comparator, 1 − MAE(model) / MAE(comparator).
- The 90th percentile of absolute error.
- MAE in peak hours (07:00 to 09:59 and 16:00 to 19:59, all days) and in off-peak hours.
- MAE by pickup hour, by weekday, and by the route's support in the primary training set (20 or more trips, 5 to 19, 1 to 4, or unseen).

The no-month model, the two cyclical baselines and the three anchor models are scored with the same metrics.

**Diagnostic.** The mean signed error (prediction minus actual) shows whether June trips are systematically faster or slower than predicted. Medians and absolute-error models estimate a typical (median) duration, so this value can be negative without any change between months. It is therefore read against the same quantity for May, which the dry run computes with identical code.

## 6. Statistical analysis

### 6.1 Primary test (paired, by trip)

For test trip *i*, let *d_i* = |*y_i* − boosting prediction| − |*y_i* − comparator prediction|. The mean of *d_i* equals the difference in MAE, and a negative value favors the boosting model. The primary test is a two-sided paired t-test on *d_i* with alpha = 0.05, reported with its 95% t-interval.

The test sample is a uniform random sample of the eligible June trips. Trip-level inference therefore answers this question: over all eligible June 2025 trips, does the boosting model have a lower MAE than the comparator, given the two fitted models?

A paired trip bootstrap (10,000 draws, seed 4411025) gives distribution-free intervals for the difference and for the relative reduction. It serves as a check on the t-interval.

**Decision on the unit of the primary test (resolved on November 21).** The trip-level t-test stays the primary test, as in the November 16 draft. The development results in the report use the paired date bootstrap, which treats days as the units. For June, that same date bootstrap, with the same draws and seed, is computed as robustness check R1 (Section 6.2), and the result statement names it (Section 7). The reason for keeping trips as the primary unit: the June sample is a uniform random sample of the eligible June 2025 trips, and the pre-specified question is about those trips. The date bootstrap asks a broader question, about days like those of June 2025, and rests on only 30 clusters.

### 6.2 Robustness checks (paired, by cluster)

Trips on the same day share weather, events and traffic. Trips from the same pickup zone share local conditions. Two paired cluster bootstraps therefore resample whole clusters and recompute the trip-weighted MAE difference and the relative reduction. Each uses 10,000 draws with seed 4411025, the method of the October 25 and November 9 intervals:

- **R1, by day:** clusters are the June pickup dates (up to 30).
- **R2, by zone:** clusters are the pickup zones.

For each grouping, the script also reports in how many clusters the boosting model has the lower error and gives a two-sided sign test.

### 6.3 Pre-specified secondary comparison: the month input (added on November 21)

**Question (staff feedback, F1 in Section 9).** Does the month input make the primary model worse on a month that never occurs in training?

**Comparison.** The primary model (with month) against the no-month model, both fitted on the primary training set and scored on the same 25,000 June trips. For trip *i*, *m_i* = |*y_i* − primary prediction| − |*y_i* − no-month prediction|; a negative mean favors keeping the month input.

**Test.** A two-sided paired t-test on *m_i* with alpha = 0.05 and its 95% t-interval. The day-cluster bootstrap of Section 6.2 (June pickup dates, 10,000 draws, seed 4411025) is reported beside it. This is a single pre-specified comparison. It is not adjusted for multiplicity and is not part of the Holm family of Section 6.4.

**Statement.** The script chooses one of three statements from the t-test, and the report gives it whatever it shows, together with the MAE of both models, the t-interval, the p-value and whether the day-cluster interval excludes zero:

| Outcome of the paired t-test | Statement |
|---|---|
| p < 0.05 and mean *m_i* < 0 | The month input helped on June: the primary model has a significantly lower MAE than the same model without month. |
| p < 0.05 and mean *m_i* > 0 | The month input hurt on June: the same model without month has a significantly lower MAE than the primary model. |
| p ≥ 0.05 | There is no significant difference between the primary model and the same model without month on June. |

**No model switch.** The primary model keeps the month input whatever this comparison shows. It was selected on May by the development rule, and replacing it because of a June result would be selection on the test month. If the month input hurts, the report says so and gives the no-month model's June MAE as a secondary result.

**Development evidence (not a prediction for June).** On May, with January to April training, removing the month raised the MAE from 3.648 to 3.713 minutes, a difference of −0.066 minutes with 95% date-bootstrap interval [−0.084, −0.045] (`contrasts_2026-10-25/summary.json`). In that setting, too, the evaluated month never occurred in training. The month-substitution diagnostic of Section 4 is kept.

### 6.4 Secondary comparisons among the seven main models

The script runs paired t-tests by trip for all 21 pairs among the seven main models. A Holm adjustment over the 21 p-values controls the family-wise error rate at 0.05. A model is called significantly better than another only when the Holm-adjusted p-value is below 0.05, and the sign of the mean difference gives the direction. For each model against the primary model, the main table also shows the trip-level t-interval and the day-cluster interval.

**Difference from Table 2 of the report, and a robustness family.** Unlike Table 2 of the report draft, which tests the May pairs with the paired date bootstrap, this pre-specified June family uses trip-level t-tests, for the reason given in Section 6.1: the June sample is a uniform random sample of the eligible June 2025 trips, and the question is about those trips. So that the June table can be read beside Table 2, the script also computes the Table 2 method on June for the same 21 pairs, as a labeled robustness family: paired date-bootstrap intervals (10,000 draws, seed 4411025) with two-sided bootstrap p-values 2(k + 1)/(B + 1), Holm-adjusted, and exact two-sided sign tests over dates on the daily MAE, Holm-adjusted in the same way (`build_report_draft.py` of the November 16 draft). The dry run checks that this code reproduces the report's May pairwise results (`generated/pairwise_tests_may.csv`) from the stored development predictions. The trip-level family decides "significantly better" in the June results; the script lists every pair whose verdict differs between the two families, and the report names them.

### 6.5 Exploratory analyses

These analyses are reported with unadjusted intervals and are never used for selection:

- The three remaining feature controls (zones only, no destination, no pickup zone) against the full primary model.
- The anchor (January to April) boosting model against the anchor baseline.
- The primary boosting model against the anchor boosting model, which isolates the effect of adding May to training.
- **The month input in the reviewer's setting (added after the plan review):** the anchor boosting model against the same model without month, both fitted on the anchor (January to April) set, with the trip-level t-interval and the day-cluster interval. No statement rule; Section 6.3 remains the pre-specified month comparison.
- The month diagnostic (Section 4).
- **The route-specific weekly profile (added on November 21):** its metrics, the primary model against it, and it against the primary comparator, each with the trip-level t-interval and the day-cluster interval, and the counts of trips at each of its back-off levels. It equals the comparator on most trips by construction (Section 4).
- **The pooled weekly cycle (added after the plan review):** its metrics, the primary model against it, it against the primary comparator, and it against the route median, each with the trip-level t-interval and the day-cluster interval; the 168 factors, their range and the number of training trips per slot; the relative MAE reduction of the primary model against it (printed beside C2, Section 7).
- **The June learning curve (added on November 21):** the MAE of the primary model configuration and of the primary comparator, each fitted on the 1/4 and 1/2 subsets of Section 3 (three seeds each) and on the full primary set; the mean, minimum and maximum over seeds, and the mean difference. The ranges describe subsample variation, not confidence intervals. No tests.
- Error breakdowns by hour, weekday, peak period and route support for the seven main models, the no-month model and the two cyclical baselines. These are descriptive and carry no tests.

### 6.6 What the intervals do not cover

All intervals are conditional on the fitted models and ignore training-sample variability. For scale: in development, three different training subsamples of the same size (25,000 or 50,000 rows) changed May MAE by at most 0.023 minutes (`contrasts_2026-10-25/summary.json`, learning curve). The June learning curve gives the same kind of spread for June.

Because no choice is made on June, the June comparison carries no selection bias from the May model choice. It covers one month of one year. It does not establish seasonal or year-round performance.

## 7. What counts as the result

**The result.** The result is the primary comparison on June 2025:

- the MAE of the boosting model (31 leaves, primary training set);
- the MAE of the route + 3-hour block + weekend median, fit on the same rows;
- their paired difference, with the 95% t-interval and p-value from Section 6.1;
- the relative MAE reduction.

These numbers are reported first and in full, whatever their values.

**Pre-specified criteria.** The script computes all of them:

| Code | Criterion | Origin |
|---|---|---|
| C1 | Boosting MAE is at most 5.0 minutes | Proposal, item 3b |
| C2 | Relative MAE reduction against the comparator is at least 10% (point estimate, as proposed). As a stricter supplementary reading, the script also reports whether the trip-bootstrap lower bound reaches 10%. | Proposal, item 3b |
| C3 | Boosting is significantly better: paired t-test p < 0.05 and the upper end of the 95% interval below zero | Section 6.1 |
| R1 | Day-cluster 95% interval lies entirely below zero | Section 6.2 |
| R2 | Pickup-zone-cluster 95% interval lies entirely below zero | Section 6.2 |

**Reporting language.** The script chooses the statement from C1 to C3, R1 and R2 (`result_statement()`) and prints it in `Summary.md`; the report uses it unchanged. "The comparator" below is the strongest baseline selected on May in development, the route + 3-hour block + weekend median.

| Outcome | Statement in the report |
|---|---|
| C1, C2 and C3 met | The proposal's targets were met on held-out June 2025 data, and the improvement over the comparator is statistically significant. |
| C3 met, but C1 or C2 not met | The boosting model is significantly better than the comparator on held-out June 2025 data, but falls short of the proposed target; the unmet criterion (C1, C2 or both) is named. |
| C3 not met | There is no significant improvement over the comparator on June 2025. |

When C3 is met, "Robust to day and zone clustering" is added only when R1 and R2 both hold; otherwise each failed check (R1, R2 or both) is named.

**A stronger simple baseline exists on May.** In the dry run of this revision (May, development data) the pooled weekly-cycle baseline, added after the plan review, has a lower MAE than the comparator: 4.000 against 4.303 minutes. Against it, the primary model's relative MAE reduction on May is 8.4% (3.662 against 4.000 minutes), below the proposal's 10% target, while the reduction against the comparator is 14.9% (`dry_run_2026-11-21_v3/DRY_RUN_Summary.md`; the same values were first computed in `dry_run_2026-11-21_v2/`). The comparator is not replaced. The proposal's target refers to the strongest baseline selected on May in development, the pooled baseline was not among the development candidates, and the reviewer asked for it as an exploratory baseline; replacing the comparator on the day of freezing would change the primary analysis without review. Instead, the script prints the primary model's June relative MAE reduction against the pooled baseline, with its trip-level and day-cluster intervals, directly beside C2, and the report must state that a stronger simple baseline exists and give that reading next to the primary result.

**Secondary result.** The month comparison of Section 6.3 is reported next, with the statement the script chose. Exploratory results (Section 6.5) follow and are labeled exploratory.

**Fixed rules for the run:**

- The comparator remains the route + 3-hour block + weekend median even if another baseline, including either cyclical baseline, does better on June. Such an outcome is reported from the secondary and exploratory tables.
- The primary model remains the boosting model with month, trained on the primary set, even if the no-month model, an anchor model or a learning-curve fit does better on June.
- May results remain development evidence. The report presents June as the only test result.
- If the run fails after the June file has been read, only a defect that does not depend on the results may be fixed. The fix, its reason and the timestamps are logged, and every attempt stays in `final_run/Console.log`; the `Run_Record.json` of each earlier attempt is kept beside it. A failure that needs no code change is rerun with the same `FROZEN.json`. A code fix needs a re-freeze, in this order: rename `FROZEN.json` to `FROZEN_superseded_<n>.json`; fix only the technical cause; run a new dry run of the fixed script into a fresh folder; freeze again. The June copy stays in `test_data/` and `Test_Source_Record.json` is kept: the re-freeze accepts them only when the record was written after a superseded freeze and the copy still matches the record and the download record, and `FROZEN.json` records this. Then `final` is rerun on the same recorded June file. No analysis choice changes after June data have been read.
- `final` refuses once any completed final run exists in this folder, and it writes only into `final_run/`.
- Any other departure from this plan is labeled a deviation, and the result under the frozen plan is still reported.

## 8. Execution order and safeguards

The steps run in this order:

1. Freeze. The student, or a Claude Code agent acting for the student in the student's session, carries out this step, and `FROZEN.json` records who did (`frozen_by`). `freeze` requires a completed dry run of the identical script whose plan equals this plan apart from the status line.
2. Copy the sealed June file into `test_data/`.
3. Record and check its hash with `record-test-source`.
4. Run the evaluation once with `final`.

README.md lists the exact commands.

The final mode refuses at the first failed gate, before the June file is opened:

1. No completed final run exists anywhere in this folder, and the output folder is `final_run/`.
2. `FROZEN.json` exists. The plan and script SHA-256 values match it, and the first status line of the plan starts with "Status: FROZEN".
3. Python 3.12 with the pinned library versions is in use.
4. The development samples, the stored development predictions, the October 25 learning-curve row IDs and the zone lookup match their recorded SHA-256 values. These are cross-checked against `taxi/development/source_manifest.json`, `taxi/contrasts_2026-10-25/plan.json`, `taxi/rolling_validation_2026-11-09/Plan.json` and `taxi/Package_Manifest.json`.
5. The seven main models, the four feature controls and the six October 25 learning-curve fits reproduce the stored May predictions to within 1e-9 minutes, and the learning-curve training rows equal the stored row IDs.
6. The final training-set sizes equal Section 3 (124,989, 100,000, 31,247 and 62,494 rows).
7. The June copy in `test_data/` matches `Test_Source_Record.json` and the download record in byte size and SHA-256, and the record was written after the freeze that `FROZEN.json` names.

**Outputs in `final_run/`:**

- `Run_Record.json`, written before the June file is read (the record of any earlier attempt is kept as `Run_Record_earlier_attempt_<time>.json`)
- `Test_Sample_2025_06.parquet`
- `Test_Predictions.parquet` (every per-trip prediction, including the no-month model, the two cyclical baselines, the anchor models and the learning-curve fits, the fallback levels of the comparator and the route-specific weekly profile, and the weekly factor of each trip)
- `Results.json`
- `Group_Metrics.csv`
- `Summary.md`
- `Completed.json` (SHA-256 of every output)
- `Console.log`

The script never overwrites a completed run. Freezing also requires a completed dry run of the identical script and of the identical plan apart from its status line. If that dry run no longer reproduces every stored development result, for example after an intended plan change, freezing needs an explicit override, and `FROZEN.json` records it.

## 9. Staff feedback and decisions (November 21, 2026)

**The feedback.** Source: `Proposal_Feedback_2026-11-21.txt` in `CS441/Final_Project/`, the staff review of the proposal as pasted by the student on November 21. Grade 20 out of 20, and no red or yellow flag was shown. The reviewer found the evaluation criteria clear and noted that the test data are not derived from an existing machine-learning dataset. The reviewer also judged the project feasible, the proposal complete and the data appropriate. Under "Approach" the reviewer had no major recommendations and raised three points:

- **F1.** Training uses January to April and month is an input: will testing on a different month be worse? The reviewer suggested considering dropping the month feature.
- **F2.** Consider SARIMA or other cyclical models.
- **F3.** Experiment with varying numbers of training samples.

**Decisions.** Each decision of the November 16 draft, with the feedback that bears on it and the decision taken on November 21:

| # | Decision | Feedback | Decision on November 21 | Where it lives |
|---|---|---|---|---|
| 1 | Training window for the primary model | F1 assumes January to April training | Unchanged from the November 16 draft. January to May with the label cutoff is the primary training set; January to April is the exploratory anchor. This differs from the proposal, which described January to April training (item 4a) and did not say whether the final model would be refitted. The January to May fit was chosen on November 16, before the feedback was read: with May in training, no month lies between training and test, and the procedure is the fifth fold of the validated rolling backtest (Section 3). The proposal's exact configuration is the anchor, reported in full. This resolves part B of the report draft's open items for the training data. | Section 3; the `build_training_set` calls in `evaluate()` and `ANCHOR_TRAINING_MONTHS` |
| 2 | Test-set size and scope | None | Unchanged: 25,000 sampled June trips, as proposed (item 4b). No later month is added; only June was downloaded. | Section 2; `SAMPLE_SIZE`, `FINAL_TEST_MONTH` |
| 3 | Unit of the primary test | None | Unchanged: the trip-level paired t-test (C3). The day-cluster bootstrap, the development method of the report, is robustness check R1, and the pickup-zone bootstrap is R2; both are named in the result statement (Sections 6.1, 6.2 and 7). The 21 pairwise tests are trip-level t-tests with Holm adjustment, unlike Table 2 of the report; after the plan review, the Table 2 method is also computed on June as a labeled robustness family (Section 6.4). This resolves part B of the open items for the primary test. | Sections 6 and 7; `criteria`, `result_statement()` and `table2_family()` |
| 4 | Success thresholds | None | Unchanged: MAE at most 5 minutes and a reduction of at least 10% (proposal, item 3b). | Section 7; `TARGET_MAE_MAX_MINUTES`, `TARGET_RELATIVE_REDUCTION` |
| 5 | Population and destination proxy | None (the data were judged appropriate) | Unchanged: Manhattan only, at most 180 minutes, recorded drop-off zone as the planned destination. | Section 2; `sample_month`, `MAX_DURATION_MINUTES` |
| 6 | Month input on an unseen month | F1 | The primary model keeps the month input: it was selected on May by the development rule, and the plan makes no post-hoc model change. Added a pre-specified secondary comparison of the primary model against the same model without month, both trained on the primary training set: paired t-test by trip plus the day-cluster bootstrap, reported whatever it shows (Section 6.3). The month-substitution diagnostic is kept (Section 4). After the plan review, the same comparison is also made in the reviewer's own setting, on the anchor (January to April) set, as an exploratory analysis (Section 6.5). | Sections 4, 6.3, 6.5 and 7; `SECONDARY_MONTH_MODEL`, `FEATURE_CONTROLS['no_month']`, `month_reading()`, `ANCHOR_NO_MONTH` |
| 7 | Further baselines or metrics requested by the staff | F2 and F3 | Exploratory additions, fixed before any June record is read. (a) For F3, a June learning curve: the primary model configuration, and the primary comparator, fitted on fixed nested 1/4 and 1/2 subsets of the primary rows (seeds 441, 442 and 443) and on the full set (Sections 3 and 6.5). (b) For F2, two cyclical baselines (Section 4): the route-specific weekly profile (route by hour-of-week median with back-off), which equals the comparator on most trips by construction, and, after the plan review, the pooled weekly cycle (route median times a city-wide hour-of-week factor), which every trip uses. SARIMA itself is not fitted, for the reasons given in Section 4. | Sections 3, 4 and 6.5; `CYCLICAL_BASELINE`, `CYCLICAL_LEVELS`, `WEEKLY_FACTOR_BASELINE`, `weekly_factor_baseline()`, `LEARNING_CURVE_FRACTIONS`, `LEARNING_CURVE_SEEDS`, `nested_subsets()` |

**Agreement with the report draft.** Part B of `final_report_draft_2026-11-16/report/open_items.txt` asked that this plan and Section 4.1 of the report agree on the training data and on the primary test. The plan resolves both above (decisions 1 and 3). The report draft is a read-only source and still shows both choices as open in the dashed "Final test (June 2025)" box of Section 4.1. When the report is next revised, that box and the statistical-test paragraph of Section 4.1 must say:

- **Training:** the final models are fitted on all saved January to May trips that ended before June began, with the label cutoff of the rolling validation (Table 3), while the development results (Table 2) come from January to April training; the January to April fit of Table 2 is reported for June as an exploratory anchor. The proposal described January to April training and did not say whether the final model would be refitted; the January to May fit was chosen on November 16, before the staff feedback was read, because it is the fifth fold of the validated rolling procedure and leaves no month between training and test.
- **Primary test:** the primary June test is the paired t-test over the test trips, because the June sample is a uniform random sample of the eligible June 2025 trips and the question is about those trips. The paired date bootstrap used for the development results is reported for June as a robustness check, with the same draws and seed, together with the pickup-zone bootstrap.
- **Pairwise tests:** unlike Table 2, the June pairwise tests are trip-level t-tests with Holm adjustment, and the day-cluster interval is shown only for each model against the primary model. The Table 2 method (date-bootstrap p-values with Holm adjustment and sign tests over dates) is reported for June as a robustness family, and any pair on which the two families disagree is named. The Section 4.1 sentence that the date bootstrap keeps "the trips of one day" together describes the development analysis.
- **Further pre-specified June outputs:** the month comparison (Section 6.3) and its exploratory repeat on the January to April set, the two cyclical baselines, the June learning curve, the Table 2 robustness family (Sections 6.4 and 6.5), the mean signed error, the pickup-zone interval, the month diagnostic and the three remaining feature controls.
- **Cyclical baselines:** the route-specific weekly profile equals the comparator on about 99% of trips by construction, so a null result for it says nothing about weekly cycles in general; the pooled weekly cycle is the baseline that tests a weekly cycle on every trip. On May it already beat the comparator (Section 7), so the report states that a stronger simple baseline than the comparator exists and gives the primary model's June relative reduction against it beside C2.

Sections 2.1 and 3.1 of the report draft describe January to April as the training data ("All methods are fitted on the same ... training trips from January--April 2025" and "Training: January--April"). They describe the development split correctly, but in the same revision they must add that the June models are fitted on January to May with the label cutoff, as above.

Three further statements in the report draft became outdated on November 21 and must be corrected in the same revision: Section 3.1 says that the June 2025 file "has not been downloaded"; Section 4.3 says that "The June file has not been downloaded"; and the dashed box of Section 4.1 says that a written evaluation plan fixes the training months, inputs, settings, baseline and statistical test "before the June file is downloaded". All three must instead say that the file was downloaded on November 21 and stayed sealed, unopened, until the plan was frozen, and that the plan was frozen before any June record was read.

**Not added.** The other optional changes listed in part B of the open items (ridge penalty tuning, a larger training sample, new features such as holidays or zone geometry) are left out. The staff did not ask for them, and they would need new development runs.

**To freeze:** edit the first status line of this file so that it begins with "Status: FROZEN" followed by the date. Then run the `freeze` command in README.md, which writes `FROZEN.json`. No other line of this file may change between the dry run and the freeze.

## 10. Development evidence behind this plan

| Evidence | Value | Source (under `taxi/`) |
|---|---|---|
| Development split | 100,000 training trips from January to April 2025 (25,000 per month) and 25,000 May validation trips | `development/development_summary.json` |
| Eligible trips per development month | 2,931,690 (January) to 3,599,328 (May). Each 25,000-trip sample is under 1% of its month. | `development/development_summary.json` |
| Selected model, May MAE | Boosting with 31 leaves, 3.648 minutes | `development/development_summary.json` |
| Strongest of the four development baselines, May MAE | Route + 3-hour block + weekend median, 4.303 minutes | `contrasts_2026-10-25/summary.json` |
| May difference, boosting minus baseline | −0.656 minutes, 95% date-bootstrap interval [−0.697, −0.611], a 15.2% reduction | `contrasts_2026-10-25/summary.json` |
| Rolling validation, February to May | Reductions of 22.9%, 19.4%, 16.2% and 14.9%. All four 95% intervals lie below zero. | `rolling_validation_2026-11-09/Results.json` |
| May fold under the label cutoff | 3.662 versus 4.303 minutes, interval [−0.681, −0.598], width 0.083 minutes | `rolling_validation_2026-11-09/Results.json` |
| Month input on May | Without month: 3.713 versus 3.648 minutes; difference −0.066, interval [−0.084, −0.045] | `contrasts_2026-10-25/summary.json` |
| Training size on May | Mean MAE 3.856 minutes with 25,000 rows (range 3.846 to 3.868 over three subsamples), 3.768 with 50,000 (3.759 to 3.782) and 3.648 with all 100,000 | `contrasts_2026-10-25/summary.json` |
| Training-subsample spread | At most 0.023 minutes across three subsamples at 25,000 and 50,000 rows | `contrasts_2026-10-25/summary.json` |

If June behaves like the development months, the width of the May interval suggests that 25,000 test trips give a precise comparison. This plan does not assume that June behaves like May.

## 11. Dry run

A dry run exercises the complete code path with May 2025 standing in for June. It uses the saved development data only, and every output is labeled DRY RUN. No June data are involved, and the dry run never opens the June file. The dry run of this revision is in `dry_run_2026-11-21_v3/`. Before it ran, the `final` subcommand was invoked in this folder and refused because `FROZEN.json` does not exist. The shell transcript of that invocation is kept as `dry_run_2026-11-21_v3/Manual_Transcript_Final_Mode_Refusal.txt`; it is a manual transcript, and the dry run does not hash it as one of its outputs. The dry run also records the same refusal itself (`final_mode_gate` in its run record). README.md summarizes what the dry run checked. `dry_run_2026-11-21_v2/` is a dry run of the same script with an earlier text of this plan, before the May reduction against the pooled baseline was added to Section 7 and this sentence to Section 11; its prediction and group-metric files are byte-identical to those of `dry_run_2026-11-21_v3/`.

The dry runs of the earlier November 21 draft (`dry_run_2026-11-21/`) and of the superseded November 16 draft (`dry_run_2026-11-16/`) are kept for the record; `freeze` ignores both because their script hashes differ. In `dry_run_2026-11-21/`, the file `DRY_RUN_Final_Mode_Refusal.txt` is a manual transcript written by hand before that dry run, although its name carries the `DRY_RUN_` prefix and that dry run's completion record lists its hash.

## 12. Changes

**Part A: from the November 16 draft, after the staff feedback (November 21)**

1. Section 9 records the staff feedback and a decision for each of the seven listed decisions.
2. New pre-specified secondary comparison: the primary model against the same model without month (Section 6.3), with its own reading rule. The no-month model leaves the exploratory feature controls.
3. New exploratory analyses: the cyclical baseline (Section 4) and the June learning curve (Sections 3 and 6.5), with the reasons SARIMA itself is not fitted (Section 4).
4. The reproduction gate now also covers the four feature controls and the six October 25 learning-curve fits, including their training row IDs (Section 4, Section 8 gate 4).
5. The June file was downloaded before freezing. Its size and SHA-256 recorded at download are fixed in the plan and the script, and the integrity checks of Section 2 replace the draft's "download after freezing" step. The final run reads a copy in `test_data/`, so `taxi/` stays unchanged.
6. The training window and the unit of the primary test are confirmed as resolved decisions, with the wording that the report's Section 4.1 must use (Section 9).
7. The plan file is now `Final_Evaluation_Plan.md` in `final_2026-11-21/plan/`. The script locates `taxi/` two levels up, as before.

**Part B: after the review of that revision (November 21, before any June record was read)**

The review found no defect in the code, the integrity checks or the dry run, and listed gaps in the text and in the safeguards. Each item below answers one finding; the earlier revision is kept in `superseded_reviewed_version_2026-11-21/`.

1. **Re-freezing.** The recovery after a failed final run that needs a code fix now works in code: a re-freeze accepts the existing June copy only under the conditions of Section 7, and `FROZEN.json` records them. The whole path (freeze, copy, record, a simulated failure after the test file was read, fix, new dry run, re-freeze, completed run, refusal of a second run) was run end to end in a scratch copy of this folder with a synthetic stand-in for the test file built from May trips (README.md).
2. **Pairwise tests.** Section 6.4 states that the June pairwise family differs from Table 2, and the Table 2 method is computed on June as a labeled robustness family; the dry run checks it against the report's May pairwise results.
3. **Training window.** Sections 3 and 9 state that the January to May fit differs from the January to April training the proposal described and the staff assumed.
4. **Report corrections.** Section 9 lists the third outdated statement (the Section 4.1 box), the wording for Sections 2.1 and 3.1, the reason for the trip as the primary unit and the wording for the pairwise tests.
5. **Cyclical baselines.** Section 4 states that the route-specific weekly profile equals the comparator on most trips by construction, and adds the pooled weekly cycle, which every trip uses. Section 7 records that it beat the comparator on May and how that is reported.
6. **Versions.** scipy 1.18.1 and threadpoolctl 3.7.0 are pinned and checked, like the other libraries.
7. **Freeze tied to the dry run.** `freeze` refuses unless the plan equals the plan of a completed dry run of the same script, apart from the status line, and records who froze.
8. **Result statement.** The script chooses the Section 7 statement and names any unmet target and any failed robustness check.
9. **Run once, in order.** `final` refuses once a completed final run exists and writes only into `final_run/`; each attempt's run record is kept; `final` refuses a test-source record that was not written after the freeze named in `FROZEN.json`; `freeze` refuses a missing or wrong-size sealed file.
10. **Unretrievable test file.** Section 2 says what happens if the sealed bytes cannot be retrieved.
11. **Provenance.** Section 11 labels the hand-written refusal transcript of the earlier dry run, and the new transcript is kept outside the dry run's hashed outputs. README.md replaces a claim that could not be checked.
12. **F1 in the reviewer's setting.** An exploratory no-month fit on the January to April set (Sections 3 and 6.5).
