CS441 taxi travel-time project - local development evidence, October 25, 2026

Read CS441_Taxi_Development_Report.pdf (three pages) for the current findings.
The model's May MAE is 3.6476 minutes, compared with 4.3034 for the stronger
route/three-hour-block/weekend baseline: a 15.2% validation reduction.
Feature controls and three-seed training-size comparisons are included.
The original model is unchanged. June remains unopened for the final evaluation.

Experiment reproduction
Install requirements.txt. run_development.py downloads official January-May 2025
yellow-taxi files (roughly 335 MB), samples 25,000 eligible rows per month, trains
on January-April and validates on May. The saved samples are already included.
To replay only the new contrasts without downloads, create a fresh directory
beside contrasts_2026-10-25, copy run_contrasts.py into it, and execute that copy.
It reads the existing development/ samples and writes into its own directory.
The saved completed run is protected against accidental overwrite.

development/ preserves original plans, source hashes, samples and predictions.
contrasts_2026-10-25/ contains the prespecified plan, all model predictions,
training subset IDs, metrics, source hashes and independent verification.
Its README.txt describes each file. Raw downloads and local dependencies are
excluded from the independent ZIP; sources and exact sample hashes are retained.

Report reproduction
Install report_requirements.txt as well. build_report.py rebuilds the three-page
PDF and figures from saved results. The shared typography requires kpsewhich
and the TeX Times font files utmr8a, utmb8a, utmri8a and utmbi8a.
The package contains only this taxi project. It remains local development work.
