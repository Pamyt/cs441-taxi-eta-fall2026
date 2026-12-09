# CS441 taxi project | Final evaluation plan (November 21 revision)

Jinwu Hu (jinwuhu2) | November 21, 2026

This folder holds the revised plan for the single held-out evaluation of "Pre-Trip Taxi Travel Time Estimation in Manhattan", the script that carries the plan out, and a dry run of that script. It was copied from `../../final_report_draft_2026-11-16/final_evaluation_plan/`, which stays unchanged, and revised after the staff feedback on the proposal (`../../Proposal_Feedback_2026-11-21.txt`).

**Current state.** The plan is a final draft and is not frozen; there is no `FROZEN.json`. The June 2025 file was downloaded on 2026-11-21 at about 07:59 CST, before freezing, and is sealed in `../../final_test_data_2026-11-21/` (read-only, never opened). There is no copy in `test_data/`, no June record has been read, and no final test result exists. Freezing is the student's step.

## Contents

| File | Purpose |
|---|---|
| `Final_Evaluation_Plan.md` | The evaluation plan: test file and its integrity checks, training rows, models, metrics, tests, what counts as the result, safeguards. Section 9 records the staff feedback and the decision for each of the seven listed decisions; Section 12 lists the changes from the November 16 draft. |
| `run_final_evaluation.py` | Implements the plan with five subcommands: `preview`, `dry-run`, `freeze`, `record-test-source` and `final`. It never downloads anything and blocks network connections in its own process. |
| `Training_Set_Preview.json` | The final training sets and the learning-curve subsets, computed by `preview` from the saved development samples only. |
| `dry_run_2026-11-21/` | The complete pipeline of this revision, run with May 2025 standing in for June. Every file name starts with `DRY_RUN_`, and every file carries a DRY RUN label. |
| `dry_run_2026-11-16/` | The dry run of the superseded November 16 script, kept for the record. `freeze` ignores it because its script hash differs. |
| `test_data/` | Does not exist yet. The sealed June file is copied here only after freezing. |

Paths beginning with `taxi/` are relative to `CS441/Final_Project/`. Run every command from this folder with the project runtime; the script adds `taxi/.runtime` to its own path. The flags `-I -B` keep the run isolated from user site packages and stop Python from writing bytecode into `taxi/`:

```sh
/opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py <subcommand>
```

## What changed after the staff feedback

The reviewer raised three points (plan Section 9): whether the month input makes predictions worse on a month outside training (F1), SARIMA or other cyclical models (F2), and varying the number of training samples (F3).

- **Primary model and primary comparison unchanged.** Boosting with 31 leaves against the route + 3-hour block + weekend median, both selected on May by the development rule, both fitted on January to May with the label cutoff. The primary test stays the paired t-test by trip, with the day-cluster and pickup-zone-cluster bootstraps as named robustness checks.
- **F1: new pre-specified secondary comparison.** The primary model against the same model without month, both on the primary training set, paired t-test by trip plus the day-cluster bootstrap, with a fixed three-way statement chosen by the script. The primary model is not replaced whatever it shows. The month-substitution diagnostic is kept.
- **F2: one cyclical baseline.** The route by hour-of-week median (168 weekly slots, at least 10 trips), backing off to the primary comparator's chain. Plan Section 4 explains why SARIMA itself does not fit trip-level prediction from a fixed origin.
- **F3: June learning curve.** The primary model configuration and the primary comparator fitted on nested 1/4 and 1/2 subsets of the primary rows (31,247 and 62,494 rows; seeds 441, 442 and 443) and on the full set.
- **Stronger reproduction gate.** Before the test file is opened, 17 fits (the seven main models, the four feature controls and the six October 25 learning-curve fits) must reproduce the stored May predictions, and the learning-curve training rows must equal the stored row IDs.
- **June file downloaded before freezing.** Its size and SHA-256 recorded at download are fixed in the plan and the script; the final run reads a byte copy in `test_data/`, made after freezing and checked against that record.

## What the dry run shows

> **DRY RUN.** May 2025 development data stand in for the June 2025 test month. The numbers below are development numbers, not test results.

The dry run used this plan (SHA-256 `3f5c7d15…`) and this script (SHA-256 `1bb2aec3…`), as recorded in `dry_run_2026-11-21/DRY_RUN_Completed.json`. Once the libraries had loaded, the pipeline took 36 seconds (`DRY_RUN_Console.log`, 21:19:19 to 21:19:55 UTC). It checked the following:

- **Final mode refuses.** Before the dry run, the `final` subcommand was invoked in this folder. It stopped because `FROZEN.json` does not exist, before importing libraries or reading any data (`DRY_RUN_Final_Mode_Refusal.txt`).
- **The models are reproduced exactly.** Before reading the stand-in test file, the script refit 17 models on the original January to April sample: the seven main models, the four feature controls (including the no-month model) and the six October 25 learning-curve fits. Every May prediction matched the stored development predictions, with a largest absolute difference of 0.0 minutes, and the six learning-curve training sets equal the stored row IDs.
- **The June training sets equal the plan.** Computed from the development samples only: 124,989 primary rows (11 removed by the cutoff), 100,000 anchor rows, and learning-curve subsets of 31,247 and 62,494 rows.
- **The sampling code is the development code.** Re-sampling May from the raw TLC file with seed 44105 gives 4,591,845 raw and 3,599,328 eligible rows, as in `taxi/development/development_summary.json`, and a sample identical to `taxi/development/sample_2025_05.parquet`.
- **The stand-in run equals the November 9 rolling-validation May fold.** All 17 cross-checks passed: the 15 checks of the November 16 dry run and the two new code checks (the cyclical baseline equals the comparator wherever it backs off, and the learning-curve subsets are nested). Per-trip predictions differ by 0.0 minutes. The boosting and baseline MAEs are 3.662 and 4.303 minutes, and the day-cluster interval is [−0.681, −0.598], as in `taxi/rolling_validation_2026-11-09/Results.json`.
- **The June file was not touched.** The dry run never opens, hashes or lists the sealed file. `DRY_RUN_Run_Record.json` records that no copy exists in `test_data/`.
- **All planned analyses run and are reported** (`DRY_RUN_Summary.md`):
  - the primary paired t-test by trip: difference −0.641 minutes, interval [−0.671, −0.611], with the day-cluster interval [−0.681, −0.598] and the pickup-zone-cluster interval [−0.736, −0.570];
  - the secondary month comparison: MAE 3.662 with month against 3.708 without, difference −0.046 minutes, t-interval [−0.055, −0.038], day-cluster interval [−0.062, −0.028]. On May the script's statement is that the month input helped;
  - the cyclical baseline: MAE 4.303 minutes, against 4.303 for the comparator (difference −0.001 minutes, t-interval [−0.002, 0.001], p = 0.34). Its hour-of-week level was used for only 205 of the 25,000 May trips, so it differs little from the comparator. This was seen after the baseline had been fixed and did not change it;
  - the learning curve: boosting MAE 3.867, 3.758 and 3.662 minutes with 24,999, 49,998 and 99,996 training rows, against 5.071, 4.651 and 4.303 for the comparator, so the gap narrows from −1.205 to −0.893 to −0.641 minutes as the training set grows;
  - the 21 Holm-adjusted pairwise tests, of which route median against route + hour median is the only non-significant pair;
  - the three feature controls, the anchor comparison, the month diagnostic (replacing May's month value by April's changes no prediction) and the group breakdowns.

  With May as the test month, the primary and anchor training sets coincide. In the final run they differ.

## Freezing and running

Only the student carries out these steps, in this order.

1. **Revise if needed.** Edit the plan and the script together.
2. **Repeat the dry run after any change.** Run it into a fresh folder and read its `DRY_RUN_Summary.md`. The `freeze` command requires a completed dry run of the identical script.

   ```sh
   /opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py dry-run --out dry_run_<date>
   ```

3. **Mark the plan as frozen.** Edit the first status line of `Final_Evaluation_Plan.md` so that it begins with "Status: FROZEN", followed by the date. The file may be renamed; pass the new name with `--plan`.
4. **Freeze.** This writes `FROZEN.json` with the SHA-256 of the plan and of the script, and the sealed file's metadata (size and permissions; the file is not opened). It refuses if `test_data/` already holds a copy of the June file.

   ```sh
   /opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py freeze --confirm-staff-feedback-read
   ```

5. **Copy the sealed June file into `test_data/`.** The copy keeps the read-only permission.

   ```sh
   mkdir -p test_data
   cp -p "../../final_test_data_2026-11-21/yellow_tripdata_2025-06.parquet" test_data/
   ```

6. **Record and check the copy.** This hashes the copy (bytes only; the records are not opened) and writes `Test_Source_Record.json` only if the size and SHA-256 equal the values recorded at download (73,542,954 bytes; `1bea7f5b…e1b6`).

   ```sh
   /opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py record-test-source
   ```

7. **Run the evaluation once.** This writes `final_run/`.

   ```sh
   /opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py final
   ```

   Before it opens the June file, final mode checks these gates in order:
   - `FROZEN.json` matches the plan and the script, and the plan's status line reads FROZEN;
   - the library versions match development;
   - the development inputs match their recorded hashes;
   - the 17 reproduction fits match the stored development predictions exactly;
   - the training-set sizes match the plan;
   - the June copy matches `Test_Source_Record.json` and the download record.

   `final_run/Run_Record.json` is written before June is read. Then the script writes `Results.json`, `Summary.md`, `Test_Predictions.parquet`, `Group_Metrics.csv`, `Test_Sample_2025_06.parquet` and `Completed.json`. `Console.log` keeps every attempt, and a completed run is never overwritten.
8. **Report the result as Section 7 of the plan defines it.** The June numbers belong in Section 4 (Experiments and Analysis) of the report template, beside the May development results. Plan Section 9 lists the wording that the report's Section 4.1 needs, and two report sentences that still say the June file has not been downloaded.

**Re-freezing.** To re-freeze after a documented correction, rename `FROZEN.json` (for example to `FROZEN_superseded_1.json`), record the reason, repeat steps 2 to 4, and then rerun `final`. Plan Section 7 covers failures after the June file has been read.

## Subcommand reference

| Subcommand | Reads | Writes |
|---|---|---|
| `preview` | Saved development samples | `Training_Set_Preview.json` |
| `dry-run [--out DIR]` | Development samples, stored development predictions and learning-curve row IDs, the May 2025 raw file | `DIR/DRY_RUN_*` (default `dry_run/`). A completed dry run is never overwritten. It never opens the June file. |
| `freeze --confirm-staff-feedback-read [--plan NAME]` | The plan, the script, the dry-run completion records, the sealed June file's metadata only | `FROZEN.json`. It refuses while the plan's status line is not FROZEN, when `FROZEN.json` already exists, or when `test_data/` already holds the June file. |
| `record-test-source` | `FROZEN.json`, the bytes of the June copy in `test_data/` (for hashing only) | `Test_Source_Record.json` (never overwritten), only if the copy matches the download record |
| `final [--out DIR]` | All of the above, then the June copy | `DIR/` (default `final_run/`) |

## Note on this computer (November 21)

While this revision was prepared, the disk had between 1.5 and 2.9 GiB free from 14:00 until about 15:10 CST, when space was freed by something outside this work. macOS had moved most project files to iCloud Drive as "dataless" placeholders, including `taxi/.runtime`, the development samples, the May raw file and the sealed June file, so every file the script reads is fetched from iCloud on first access. Jobs from other sessions were running at the same time, with a load average of up to about 79. A test dry run in a scratch folder, started at 14:15, spent 32 minutes loading the libraries; the dry run in `dry_run_2026-11-21/`, started after space had been freed, took under 3 minutes in total. Before the final run, keep enough free space for the files to stay local (the June copy alone is 73.5 MB), and run nothing else at the same time.
