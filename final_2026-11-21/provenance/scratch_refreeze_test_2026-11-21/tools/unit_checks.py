"""Scratch unit checks of verify_test_source and result_statement (no June data; synthetic stand-in only)."""
import importlib.util, json, shutil, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('rfe', sys.argv[1])
rfe = importlib.util.module_from_spec(spec); spec.loader.exec_module(rfe)
marker = json.loads(rfe.FROZEN_FILE.read_text())
print('1 re-freeze marker accepted:', rfe.verify_test_source(marker)['record_belongs_to_superseded_freeze'])
try:
    rfe.verify_test_source({**marker, 'refreeze': None}); print('2 FAIL: accepted')
except rfe.Refusal as r: print('2 refused as expected:', r)
backup = rfe.TEST_RECORD_FILE.with_name('record_backup.json'); shutil.copy(rfe.TEST_RECORD_FILE, backup)
record = json.loads(backup.read_text()); record['recorded_utc'] = '2026-11-21T21:00:00+00:00'
rfe.TEST_RECORD_FILE.write_text(json.dumps(record))
try:
    rfe.verify_test_source(marker); print('3 FAIL: accepted')
except rfe.Refusal as r: print('3 refused as expected:', r)
shutil.copy(backup, rfe.TEST_RECORD_FILE); backup.unlink()
base = {'C1_primary_model_mae_at_most_5_minutes': True, 'C2_relative_mae_reduction_at_least_10_percent': True,
        'C3_significantly_better_paired_by_trip': True, 'R1_day_cluster_interval_below_zero': True,
        'R2_pickup_zone_cluster_interval_below_zero': True}
for change in ({}, {'R1_day_cluster_interval_below_zero': False},
               {'R1_day_cluster_interval_below_zero': False, 'R2_pickup_zone_cluster_interval_below_zero': False},
               {'C1_primary_model_mae_at_most_5_minutes': False},
               {'C1_primary_model_mae_at_most_5_minutes': False, 'C2_relative_mae_reduction_at_least_10_percent': False,
                'R2_pickup_zone_cluster_interval_below_zero': False},
               {'C3_significantly_better_paired_by_trip': False, 'R1_day_cluster_interval_below_zero': False}):
    out = rfe.result_statement({**base, **change})
    print('-', sorted(k for k, v in change.items()), '->', out['outcome'], out['unmet_targets'], out['failed_robustness_checks'], '|', out['statement'])
print('plan hash without status line equals dry-run record:',
      rfe.plan_sha256_without_status_line(rfe.HERE / 'Final_Evaluation_Plan.md') == marker['plan_sha256_without_status_line'])
