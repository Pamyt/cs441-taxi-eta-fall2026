Local taxi development contrasts - October 25, 2026

Inputs: the fixed 100,000 January-April training rows and 25,000 May validation
rows. No June records, external services or additional data were used.
The complete model reproduces every original per-trip prediction exactly.

plan.json: written before fitting; contains all controls and input hashes.
run_contrasts.py: two time-aware median baselines, four feature controls,
full-model reproduction, and nested training sizes with three subsample seeds.
runs.json and experiment.log: actual fit configurations, metrics and durations.
training_subsets.json: exact row IDs, balanced across training months.
validation_predictions.parquet: every prediction and baseline fallback level.
group_metrics.csv: errors and counts by pickup hour, weekday and route support.
summary.json: all metrics, learning curves and paired date-bootstrap intervals.
verification.json: independent baseline reconstruction, metric recomputation,
subset checks, unchanged input hashes and exact original-model reproduction.
Reference_Check.json: verified primary sources supporting the report.

The 31-date bootstrap uses 10,000 paired draws; intervals are descriptive on
development data and do not adjust for previous May model selection, multiple
comparisons or dependence across dates. The learning-curve ranges describe
three random training subsets; they are not confidence intervals.
