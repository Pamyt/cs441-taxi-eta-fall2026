# Pre-Trip Taxi Travel Time Estimation in Manhattan

CS 441 Applied Machine Learning, Fall 2026, final project.
Jinwu Hu (NetID jinwuhu2), individual project.

- **Video:** <https://uofi.box.com/s/g7m4kjjnxkt0zmhf90yrctn6omvhdu48> (5 min 23 s, narrated, with English captions; on UIUC Box, plays without signing in).
- **Report:** `final_2026-11-21/report/report.pdf`.

The model estimates how many minutes a Manhattan yellow-taxi trip will take. It sees only what is known before departure: the pickup zone, the destination zone and the departure time. The final model, M3, is histogram gradient boosting (scikit-learn) with these settings:
- absolute-error loss;
- pickup and drop-off zones as categorical features;
- hour, weekday and month as the other inputs.

## Result on the held-out month (June 2025, 25,000 trips)

| Method | MAE (minutes) |
|---|---|
| B4: route + 3-hour block + weekend median (strongest baseline in development) | 3.868 |
| B6: route median × city-wide hour-of-week factor | 3.601 |
| **M3: gradient boosting, 31 leaves (final model)** | **3.324** |

- **Against B4:** M3's MAE is 14.1% lower. The paired difference is −0.543 minutes, with a 95% confidence interval of [−0.574, −0.513].
- **Consistency:** M3 is better on 30 of 30 days and in 63 of 64 pickup zones.
- **Against B6:** M3's MAE is 7.7% lower.
- **Process:** the evaluation plan and script were frozen before the June file was read, and the final run happened once.
- **Full tables:** `final_2026-11-21/plan/final_run/Summary.md`.

## Repository map

| Path | Contents |
|---|---|
| `taxi/` | Development work. `run_development.py` handles data sampling, baselines and the first models. `development/` holds the monthly samples and the May validation predictions. `contrasts_2026-10-25/` has the feature controls and training-size runs. `rolling_validation_2026-11-09/` has the rolling-origin folds, February–May. |
| `final_2026-11-21/plan/` | The frozen evaluation plan (`Final_Evaluation_Plan.md`), its script (`run_final_evaluation.py`), the freeze record (`FROZEN.json`), the dry runs, and the single final run on June 2025 (`final_run/`). `README.md` gives the timeline. |
| `final_2026-11-21/independent_check/` | A separate script that recomputes the June results from the stored files and checks the freeze order. |
| `final_2026-11-21/provenance/` | Records of scratch tests run before the freeze. |
| `final_2026-11-21/report/` | The report source. `build_report_draft.py` writes every number, table and figure from the stored results. |
| `demo_2026-12-08/` | `taxi_eta.py`, a command-line estimator. |
| `video_2026-12-08/` | The slides of the video (`CS441_FinalProject_Slides_JinwuHu.pdf`), their source (`slides.tex`) and the table generator (`gen_tables.py`). The video itself is on UIUC Box (link at the top). |

## Data

**Source.** NYC Taxi & Limousine Commission (TLC) Trip Record Data, yellow taxi, January–June 2025: <https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page>. These are raw city records, not a dataset prepared for machine learning.

**Eligibility.** A trip is eligible when:
- both zones are in Manhattan;
- the pickup falls within the file's month;
- the required fields are complete;
- the duration is more than 0 and at most 180 minutes.

**Sampling.** 25,000 eligible trips per month, drawn uniformly at random with fixed seeds.

**Included here** (all derived from TLC data):
- `taxi/development/sample_2025_01.parquet` … `sample_2025_05.parquet`: the January–May samples.
- `final_2026-11-21/plan/final_run/Test_Sample_2025_06.parquet`: the June test sample.
- `final_2026-11-21/plan/final_run/Test_Predictions.parquet`: every method's prediction for each June test trip.
- `taxi/data/raw/taxi_zone_lookup.csv`: TLC's zone lookup table.

**Not included:** the raw monthly trip files.
- `taxi/run_development.py` downloads the January–May files from TLC, about 335 MB.
- The June file is `yellow_tripdata_2025-06.parquet`. Its size and SHA-256 are in `final_2026-11-21/plan/Test_Source_Record.json`.

## Environment

- **Packages:** Python 3.12 with numpy 2.2.6, pandas 2.2.3, pyarrow 21.0.0 and scikit-learn 1.7.2 (`taxi/requirements.txt`).
- **Local copy:** the scripts first look for these packages in `taxi/.runtime`, a local install that is not part of this repository. In any other environment, run `pip install -r taxi/requirements.txt`.
- **Final evaluation:** the script refuses to run on any Python other than 3.12.

## Reproducing

**Demo.** Refits M3 on the 124,989 January–May training trips in about a second, then answers a query:

```sh
python3 demo_2026-12-08/taxi_eta.py --pickup "Upper West Side North" --dropoff "Upper East Side North" --when "2025-06-10 17:15"
```

`--verify` compares the refit with all 25,000 stored June predictions of M3. In our run, the largest difference was 0.0 minutes; see `demo_2026-12-08/Verification.json`.

**Final evaluation.** See `final_2026-11-21/plan/README.md`. Running `final` again needs the June file in `final_2026-11-21/plan/test_data/`.

**Report.**

```sh
cd final_2026-11-21/report
latexmk -pdf report.tex
```

The tables, the figure and every number in the text are committed (`generated/`, `fig_validation.pdf`), so this rebuilds `report.pdf` without running any analysis. `python3 build_report_draft.py` writes them again from the stored results. It also reads the submitted project proposal (the targets and the planned test size), which is not in this repository, so it runs only in the original project folder. `sources_of_numbers.txt` lists the source file and field of every number.

**Slides.**

```sh
cd video_2026-12-08
python3 gen_tables.py
latexmk -pdf slides.tex
```

