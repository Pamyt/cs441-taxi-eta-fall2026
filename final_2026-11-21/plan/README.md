# CS441 taxi project | Final evaluation plan, freeze and June 2025 result

Jinwu Hu (jinwuhu2) | November 21, 2026

This folder holds the plan for the single held-out evaluation of "Pre-Trip Taxi Travel Time Estimation in Manhattan", the script that carries it out, its dry runs, the freeze record and the one final run on June 2025. It was copied from `../../final_report_draft_2026-11-16/final_evaluation_plan/`, which stays unchanged, revised after the staff feedback on the proposal (`../../Proposal_Feedback_2026-11-21.txt`), and revised again after a review of that revision.

**Current state (November 21, 16:10 CST).** The plan is frozen and the final evaluation has been run once, without any failure or retry.

| Step | Time (2026-11-21) | Record |
|---|---|---|
| Dry run of the frozen script and plan | 22:07:20 to 22:07:49 UTC (16:07 CST) | `dry_run_2026-11-21_v3/`, all cross-checks passed |
| Freeze | 22:08:55 UTC (16:08:55 CST) | `FROZEN.json` (`frozen_utc`); the status line of the plan, written by hand seconds before, says 16:09 CST |
| Copy of the sealed June file into `test_data/` | 16:09:03 to 16:09:10 CST | `logs/copy_june_console_2026-11-21.txt` |
| `record-test-source` | 22:09:15 UTC | `Test_Source_Record.json`: 73,542,954 bytes, SHA-256 `1bea7f5b…e1b6`, equal to the download record |
| `final`, attempt 1 of 1 | 22:09:31 to 22:10:01 UTC | `final_run/` (`Completed.json`), `logs/Final_Run_Attempts.log` |

The freeze and the steps after it were carried out by a Claude Code agent in a workflow run from the student's Claude Code session (workflow step "Freeze the plan and run the final evaluation once"); `FROZEN.json` records this in `frozen_by`. Nothing was submitted, uploaded or sent.

Frozen hashes: plan `771058869c004f9bd8f4a22d0bbc4f80e8f14b1e50dbeeeae6e1097e117dc1f5` (without its status line `365bb788…7504`, the same as in the dry run), script `e745e9e13c4fcd2a529f543ec4c621b32be07f1820b5b191afcf992c0375fad8`.

## June 2025 result (from `final_run/Summary.md`)

> These are the held-out test results under the frozen plan. Plan Section 7 defines how they are reported.

- **Primary comparison.** Boosting (31 leaves) MAE 3.324 minutes against 3.868 for the route + 3-hour block + weekend median; relative reduction 14.1%. Paired t-test by trip: mean difference −0.543 minutes, 95% t-interval [−0.574, −0.513], two-sided p < 1e-16 (n = 25,000). Day-cluster interval (R1) [−0.592, −0.498], with boosting better on 30 of 30 days; pickup-zone-cluster interval (R2) [−0.645, −0.465], better in 63 of 64 zones.
- **Criteria.** C1, C2, C3, R1, R2 and the stricter C2 reading (trip-bootstrap lower bound of the reduction 13.4%) are all met. The script's statement: "The proposal's targets were met on held-out June 2025 data, and the improvement over the strongest baseline selected on May in development (route + 3-hour block + weekend median) is statistically significant. Robust to day and zone clustering: R1 and R2 also hold."
- **Beside C2 (exploratory).** Against the pooled weekly-cycle baseline (MAE 3.601), the primary model's reduction is 7.7%, difference −0.277 [−0.304, −0.250] by trip and [−0.324, −0.232] by day. That baseline beat the comparator on May as well (plan Section 7), so the report must say that a stronger simple baseline exists.
- **Month input (pre-specified secondary).** 3.324 with month against 3.320 without; difference 0.004 [−0.009, 0.017], p 0.559; day-cluster interval [−0.021, 0.028]. Statement: no significant difference.

`final_run/Summary.md` has every table: all seven main models, both pairwise families (no pair differs between them), the anchor models, both cyclical baselines, the feature controls, the learning curve and the month diagnostic.

## Contents

| Path | Purpose |
|---|---|
| `Final_Evaluation_Plan.md` | The frozen plan. Section 9 records the staff feedback and the decisions; Section 12 lists the changes (part A after the feedback, part B after the review). |
| `run_final_evaluation.py` | Implements the plan: `preview`, `dry-run`, `freeze`, `record-test-source`, `final`. It never downloads anything and blocks network connections in its own process. |
| `FROZEN.json` | The freeze record: plan and script SHA-256, the dry run it rests on, the sealed file's metadata, who froze. |
| `Test_Source_Record.json` | Size and SHA-256 of the June copy, written after the freeze. |
| `test_data/` | The byte copy of the sealed June file read by the final run (read-only). |
| `final_run/` | The final run: `Run_Record.json` (written before June was read), `Test_Sample_2025_06.parquet`, `Test_Predictions.parquet`, `Results.json`, `Group_Metrics.csv`, `Summary.md`, `Completed.json`, `Console.log`. |
| `logs/` | Shell transcripts of the preview, the two dry runs of this revision, the freeze, the copy, `record-test-source` and the final run, and `Final_Run_Attempts.log`. |
| `Training_Set_Preview.json` | The final training sets, learning-curve subsets and training-data counts, computed by `preview` with the frozen script from the development samples only. |
| `dry_run_2026-11-21_v3/` | The binding dry run: frozen script, frozen plan apart from the status line. `Manual_Transcript_Final_Mode_Refusal.txt` is a shell transcript, not a script output, and is not in the dry run's hash list. |
| `dry_run_2026-11-21_v2/` | Same script, earlier plan text (before two sentences were added to Sections 7 and 11). Its prediction and group-metric files are byte-identical to v3's. |
| `dry_run_2026-11-21/`, `dry_run_2026-11-16/` | Dry runs of the reviewed November 21 draft and of the November 16 draft, kept for the record. In `dry_run_2026-11-21/`, `DRY_RUN_Final_Mode_Refusal.txt` is a manual transcript written by hand at 15:17, although its hash is listed in that dry run's `DRY_RUN_Completed.json`. |
| `superseded_reviewed_version_2026-11-21/` | The plan, script, README and preview as reviewed (plan `3f5c7d15…`, script `1bb2aec3…`), before the part B changes. |
| `../provenance/` | Copies of scratch tests run outside this folder (see below). |

Paths beginning with `taxi/` are relative to `CS441/Final_Project/`. Run every command from this folder with the project runtime; the script adds `taxi/.runtime` to its own path, and `-I -B` keeps the run isolated and stops Python from writing bytecode into `taxi/`:

```sh
/opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py <subcommand>
```

## What changed after the staff feedback (part A)

The reviewer raised three points (plan Section 9): whether the month input makes predictions worse on a month outside training (F1), SARIMA or other cyclical models (F2), and varying the number of training samples (F3). The primary model and comparison stayed unchanged; F1 became a pre-specified secondary comparison (with and without month), F2 a route-specific weekly-profile baseline, F3 a June learning curve; the reproduction gate grew to 17 fits; the early June download was recorded with its size and SHA-256.

## What changed after the review (part B)

The review found no defect in the code, the integrity checks or the dry run, and listed five gaps to fix and seven minor points. All twelve were addressed before freezing (plan Section 12, part B):

1. The re-freeze recovery after a failed final run now works in code and was tested end to end (below).
2. The June pairwise family (trip-level t-tests with Holm) is stated to differ from Table 2, and the Table 2 method is computed on June as a labeled robustness family. The dry run checks that this code reproduces `final_report_draft_2026-11-16/report/generated/pairwise_tests_may.csv` exactly from the stored predictions.
3. The January to May fit is labeled as a difference from the January to April training the proposal described.
4. Plan Section 9 now lists all three outdated report sentences and the wording for report Sections 2.1, 3.1 and 4.1.
5. The route-specific weekly profile is stated to equal the comparator on about 99% of trips by construction, and a pooled weekly-cycle baseline (route median times a city-wide hour-of-week factor) was added. Its definition was written into the script before any run computed it; the plan text describing it was written after the first run, without changing the code. It was first computed by the scratch test at 15:56 (on May, and on the synthetic stand-in); the binding dry run gives byte-identical predictions (`DRY_RUN_Test_Predictions.parquet` SHA-256 `6856d31f…` in both scratch dry runs, v2 and v3), so its definition did not change after that.
6. scipy 1.18.1 and threadpoolctl 3.7.0 are pinned and checked.
7. `freeze` refuses unless the plan equals a dry-run plan apart from the status line.
8. The script chooses the Section 7 result statement.
9. `final` refuses once a completed final run exists and writes only into `final_run/`; every attempt's run record is kept; the test-source record must postdate the freeze it names; `freeze` refuses a missing or wrong-size sealed file.
10. Plan Section 2 says what happens if the sealed bytes cannot be retrieved.
11. Provenance: the hand-written refusal transcript is labeled, and the claim below is corrected.
12. An exploratory no-month fit on the January to April set answers F1 in the reviewer's own setting.

## What the binding dry run shows (`dry_run_2026-11-21_v3/`)

> **DRY RUN.** May 2025 development data stand in for the June 2025 test month. These are development numbers, not test results.

- All gates and all 21 cross-checks passed: the 17 reproduction fits differ from the stored development predictions by 0.0 minutes; the resampled May sample equals the saved one; the stand-in run equals the November 9 rolling-validation May fold; the Table 2 method reproduces the report's May pairwise tests; the anchor fits equal the primary fits when the two training sets coincide; the pooled baseline equals the route median times its factor.
- Primary: 3.662 against 4.303 minutes (14.9%), difference −0.641 [−0.671, −0.611]; day-cluster [−0.681, −0.598]; zone-cluster [−0.736, −0.570].
- Month: 3.662 with month against 3.708 without, difference −0.046 [−0.055, −0.038]; on May the month input helped.
- Pooled weekly cycle: MAE 4.000; against the comparator −0.304 [−0.323, −0.284]; against the route median −0.369 [−0.387, −0.352]; the primary model's reduction against it 8.4%. Route-specific weekly profile against the comparator: −0.001 [−0.002, 0.001].
- Learning curve: boosting 3.867, 3.758 and 3.662 minutes with 24,999, 49,998 and 99,996 rows, against 5.071, 4.651 and 4.303 for the comparator.
- No pair differs between the trip-level family and the Table 2 family.

## Commands as run

```sh
/opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py dry-run --out dry_run_2026-11-21_v3
# edit the first status line of Final_Evaluation_Plan.md to begin with "Status: FROZEN" and the date
/opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py freeze --confirm-staff-feedback-read --frozen-by "<who freezes>"
mkdir -p test_data
cp -p "../../final_test_data_2026-11-21/yellow_tripdata_2025-06.parquet" test_data/
/opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py record-test-source
/opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py final
```

The sealed file was an iCloud placeholder ("dataless"); `cp` brought its bytes back in 7 seconds, and both the copy and the sealed file hash to `1bea7f5b…e1b6`. The sealed file keeps mode 444 and its 07:59 time stamp.

`final` now refuses: a completed final run exists. A second run is not part of the plan.

## Re-freezing (only if a failure had needed a code fix)

Not needed: the final run completed at the first attempt. The recipe, for the record (plan Section 7): rename `FROZEN.json` to `FROZEN_superseded_<n>.json`; fix only the technical cause; run a new dry run into a fresh folder; freeze again. The June copy stays in `test_data/` and `Test_Source_Record.json` is kept; the re-freeze accepts them only if the record was written after a superseded freeze and the copy still matches the record and the download record. Then rerun `final`. Log every attempt.

## Scratch tests (`../provenance/`)

- `scratch_refreeze_test_2026-11-21/` (15:56 to 16:00 CST): the whole freeze, record, failed final, fix, re-dry-run, re-freeze, completed final and run-once path, in a scratch copy of this folder with a synthetic stand-in for the test file (May 2025 trips shifted by 31 days). Read `READ_THIS_FIRST_SYNTHETIC_DATA.txt` first: the numbers in that folder are not June results.
- `scratch_dry_run_2026-11-21_1447/`: the earlier scratch dry run of the reviewed draft. The previous README said that it started at 14:15, spent 32 minutes loading libraries and that the cyclical result "was seen after the baseline had been fixed and did not change it". What the files show: it ran from 14:47:51 to 14:50:45 CST with script `3f0fd21d…` and plan `25544a8c…`, and its prediction file has the same SHA-256 (`6748c3de…`) as that of `dry_run_2026-11-21/` (script `1bb2aec3…`, edited at 14:51:55). So the 14:51 edit changed no prediction, including the cyclical baseline's. No copy of the 14:47 script was kept, so what the edit changed cannot be shown, and whether the baseline was fixed before it was first computed cannot be checked; the earlier claim is withdrawn.

## Subcommand reference

| Subcommand | Reads | Writes |
|---|---|---|
| `preview` | Saved development samples | `Training_Set_Preview.json` |
| `dry-run [--out DIR]` | Development samples, stored predictions and row IDs, the May 2025 raw file, the report's May pairwise file | `DIR/DRY_RUN_*`; never overwrites a completed dry run; never opens the June file |
| `freeze --confirm-staff-feedback-read --frozen-by WHO [--plan NAME]` | The plan, the script, the dry-run completion records, the sealed file's metadata; in a re-freeze, the June copy's bytes (hash only) | `FROZEN.json` |
| `record-test-source` | `FROZEN.json`, the June copy's bytes (hash only) | `Test_Source_Record.json` (never overwritten) |
| `final` | All of the above, then the June copy | `final_run/` only; refuses once a completed final run exists |

## Note on this computer (November 21)

Earlier in the day the disk had between 1.5 and 2.9 GiB free and macOS had moved most project files to iCloud Drive as "dataless" placeholders, so files are fetched from iCloud on first access. From 15:41 to 16:10 CST, 74 GiB were free, and the heavy steps of this revision (scratch test, preview, dry runs, final run) ran one at a time, each in under a minute.

## Still to do (the student's)

- Revise the report with the June result and the wording of plan Section 9 (training window, primary test, pairwise families, cyclical baselines, the stronger pooled baseline, the three outdated sentences).
- The video and slides are the student's own work (the specification forbids AI for them).
