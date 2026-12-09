"""Check rolling results from saved predictions and the five source samples."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd


PICKUP = 'tpep_pickup_datetime'
DROPOFF = 'tpep_dropoff_datetime'
TARGET = 'duration_minutes'
ROUTE = ['PULocationID', 'DOLocationID']
FEATURES = [*ROUTE, 'hour', 'weekday', 'month']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reconstruct_baseline(train, validation):
    """Rebuild the lookup with plain dictionaries, independent of the run code."""
    fine, block, route = (defaultdict(list) for _ in range(3))
    for origin, destination, hour, weekday, duration in train[[*ROUTE, 'hour', 'weekday', TARGET]].itertuples(index=False, name=None):
        key = (origin, destination)
        route[key].append(duration)
        block[(*key, hour // 3)].append(duration)
        fine[(*key, hour // 3, weekday >= 5)].append(duration)
    global_prediction = median(train[TARGET])
    medians = [{key: (len(values), median(values)) for key, values in group.items()}
               for group in [fine, block, route]]
    results = []
    for origin, destination, hour, weekday in validation[[*ROUTE, 'hour', 'weekday']].itertuples(index=False, name=None):
        key = (origin, destination)
        fine_n, fine_prediction = medians[0].get((*key, hour // 3, weekday >= 5), (0, 0))
        block_n, block_prediction = medians[1].get((*key, hour // 3), (0, 0))
        route_n, route_prediction = medians[2].get(key, (0, 0))
        if fine_n >= 10:
            results.append((fine_prediction, 'route_block_weekend', fine_n, route_n))
        elif block_n >= 10:
            results.append((block_prediction, 'route_block', block_n, route_n))
        elif route_n >= 5:
            results.append((route_prediction, 'route', route_n, route_n))
        else:
            results.append((global_prediction, 'global', 0, route_n))
    return list(zip(*results))


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)


def verify(project_root, output):
    plan = json.loads((output / 'Plan.json').read_text())
    report = json.loads((output / 'Results.json').read_text())
    assert sha(output / 'run_rolling_backtest.py') == plan['script_sha256']
    samples = [f'development/sample_2025_{month:02d}.parquet' for month in range(1, 6)]
    references = ['development/plan.json', 'contrasts_2026-10-25/plan.json',
                  'contrasts_2026-10-25/summary.json', 'contrasts_2026-10-25/validation_predictions.parquet']
    assert set(plan['source_files_sha256']) == set(samples + references)
    assert all(sha(project_root / rel) == expected for rel, expected in plan['source_files_sha256'].items())
    assert plan['features'] == FEATURES and plan['categorical_features'] == ROUTE
    data = [pd.read_parquet(project_root / name) for name in samples]
    predictions = pd.read_parquet(output / 'Fold_Predictions.parquet')
    assert len(predictions) == 100000 and set(predictions['month']) == {2, 3, 4, 5}
    assert set(predictions.columns) == {PICKUP, *FEATURES, TARGET, 'sample_row', 'booster',
                                      'baseline', 'baseline_level', 'baseline_training_support',
                                      'training_route_count'}
    assert [x['validation_month'] for x in report['folds']] == [f'2025-{m:02d}' for m in range(2, 6)]
    folds = []
    for month, reported in enumerate(report['folds'], start=2):
        validation = data[month - 1]
        assert reported['training_pickup_months'] == list(range(1, month))
        saved = predictions.loc[predictions['month'].eq(month)].reset_index(drop=True)
        for field in [PICKUP, *FEATURES, TARGET]:
            np.testing.assert_array_equal(saved[field], validation[field])
        np.testing.assert_array_equal(saved['sample_row'], np.arange(25000))
        cutoff = pd.Timestamp(f'2025-{month:02d}-01')
        candidates = pd.concat(data[:month - 1], ignore_index=True)
        train = candidates[candidates[DROPOFF] < cutoff]
        assert len(train) == reported['training_trips']
        assert len(candidates) - len(train) == reported['training_labels_purged_at_cutoff']
        assert len(validation) == reported['validation_trips']
        assert train[PICKUP].lt(cutoff).all() and train[DROPOFF].lt(cutoff).all()
        assert validation[PICKUP].ge(cutoff).all()
        assert not set(train[PICKUP]).intersection(validation[PICKUP])
        expected, levels, support, route_counts = reconstruct_baseline(train, validation)
        close(saved['baseline'], expected)
        np.testing.assert_array_equal(saved['baseline_level'], levels)
        np.testing.assert_array_equal(saved['baseline_training_support'], support)
        np.testing.assert_array_equal(saved['training_route_count'], route_counts)
        assert dict(Counter(levels)) == reported['baseline_fallback_counts']
        assert sum(x == 0 for x in route_counts) == reported['unseen_validation_routes']
        assert saved['booster'].ge(0).all() and np.isfinite(saved['booster']).all()
        model_errors = (saved[TARGET] - saved['booster']).abs()
        base_errors = (saved[TARGET] - saved['baseline']).abs()
        close(model_errors.mean(), reported['model_mae_minutes'])
        close(base_errors.mean(), reported['baseline_mae_minutes'])
        close(model_errors.quantile(.9), reported['model_p90_absolute_error_minutes'])
        close(base_errors.quantile(.9), reported['baseline_p90_absolute_error_minutes'])
        close(1 - model_errors.mean() / base_errors.mean(), reported['relative_mae_reduction'])
        differences = model_errors - base_errors
        close(differences.mean(), reported['difference_model_minus_baseline_minutes'])
        grouped = differences.groupby(saved[PICKUP].dt.date).agg(['sum', 'count'])
        assert len(grouped) == reported['validation_pickup_dates']
        rng = np.random.default_rng(4411025)
        indices = rng.integers(0, len(grouped), size=(10000, len(grouped)))
        resamples = grouped['sum'].to_numpy()[indices].sum(axis=1) / grouped['count'].to_numpy()[indices].sum(axis=1)
        close(np.quantile(resamples, [.025, .975]), reported['paired_date_bootstrap_95_minutes'])
        folds.append({'month': reported['validation_month'], 'prediction_rows_verified': len(saved),
                      'training_cutoff_and_disjointness_passed': True,
                      'baseline_predictions_and_fallbacks_rebuilt': True,
                      'metrics_and_bootstrap_recomputed': True})
    previous = pd.read_parquet(project_root / references[-1])
    unpurged = pd.concat(data[:4], ignore_index=True)
    prior_base, *_ = reconstruct_baseline(unpurged, data[-1])
    close(prior_base, previous['route_block_weekend_median'])
    may = predictions.loc[predictions['month'].eq(5)].reset_index(drop=True)
    for col in [PICKUP, *FEATURES, TARGET]:
        np.testing.assert_array_equal(previous[col], may[col])
    check = {
        'status': 'passed',
        'verified_utc': datetime.now(timezone.utc).isoformat(),
        'source_hashes_match_frozen_plan': True,
        'all_four_folds_verified': folds,
        'prior_unpurged_may_baseline_reconstructed': True,
        'prior_and_current_may_validation_rows_identical': True,
        'source_scope': 'The five named January–May files and four listed May/development references.',
        'booster_scores_verified_from_actual_saved_predictions': True,
        'model_retraining_used_in_verifier': False,
        'predictions_sha256': sha(output / 'Fold_Predictions.parquet'),
        'results_sha256': sha(output / 'Results.json'),
    }
    (output / 'Verification.json').write_text(json.dumps(check, indent=2) + '\n')
    print(json.dumps(check, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    verify(args.project_root.resolve(), args.out.resolve())
