"""Run the fixed CS441 taxi comparison on successive development months."""
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import json
import platform
import sys
import time

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

PICKUP = 'tpep_pickup_datetime'
DROPOFF = 'tpep_dropoff_datetime'
TARGET = 'duration_minutes'
ROUTE = ['PULocationID', 'DOLocationID']
FEATURES = [*ROUTE, 'hour', 'weekday', 'month']
TRIP_KEY = [PICKUP, DROPOFF, *ROUTE]
BASELINE_LEVELS = [
    ('route_block_weekend', [*ROUTE, 'hour_block', 'weekend'], 10),
    ('route_block', [*ROUTE, 'hour_block'], 10),
    ('route', ROUTE, 5),
]
BOOSTER = {
    'loss': 'absolute_error', 'max_leaf_nodes': 31, 'max_iter': 250,
    'learning_rate': 0.1, 'early_stopping': False, 'random_state': 441,
}
MONTHS = range(1, 6)
BOOTSTRAP_SEED = 4411025
BOOTSTRAP_DRAWS = 10000


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def save_json(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def add_time_groups(frame):
    return frame.assign(hour_block=frame['hour'] // 3, weekend=(frame['weekday'] >= 5).astype(int))


def baseline_predict(train, valid):
    values = np.full(len(valid), np.nan)
    levels = np.full(len(valid), 'global', dtype=object)
    support = np.zeros(len(valid), dtype=int)
    for label, keys, minimum in BASELINE_LEVELS:
        stats = train.groupby(keys)[TARGET].agg(['median', 'count'])
        match = valid[keys].join(stats, on=keys, validate='many_to_one')
        use = np.isnan(values) & (match['count'].fillna(0).to_numpy() >= minimum)
        values[use] = match.loc[use, 'median']
        levels[use] = label
        support[use] = match.loc[use, 'count']
    values[np.isnan(values)] = float(train[TARGET].median())
    return values, levels, support


def paired_day_interval(dates, differences):
    days, inverse = np.unique(dates, return_inverse=True)
    counts = np.bincount(inverse)
    sums = np.bincount(inverse, weights=differences)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.integers(0, len(days), size=(BOOTSTRAP_DRAWS, len(days)))
    boot = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    return len(days), np.quantile(boot, [0.025, 0.975]).tolist()


def audit_sample(frame, month):
    assert len(frame) == 25000 and not frame.isna().any().any()
    assert frame[PICKUP].dt.year.eq(2025).all()
    assert frame[PICKUP].dt.month.eq(month).all() and frame['month'].eq(month).all()
    assert np.array_equal(frame['hour'], frame[PICKUP].dt.hour)
    assert np.array_equal(frame['weekday'], frame[PICKUP].dt.dayofweek)
    duration = (frame[DROPOFF] - frame[PICKUP]).dt.total_seconds() / 60
    assert np.array_equal(frame[TARGET], duration)
    assert np.isfinite(duration).all() and duration.gt(0).all() and duration.le(180).all()


def score(pred, baseline, valid):
    actual = valid[TARGET].to_numpy()
    model_error, baseline_error = np.abs(actual - pred), np.abs(actual - baseline)
    model_mae, baseline_mae = float(model_error.mean()), float(baseline_error.mean())
    days, interval = paired_day_interval(valid[PICKUP].dt.strftime('%Y-%m-%d'), model_error - baseline_error)
    return {
        'model_mae_minutes': model_mae,
        'baseline_mae_minutes': baseline_mae,
        'difference_model_minus_baseline_minutes': float((model_error - baseline_error).mean()),
        'relative_mae_reduction': 1 - model_mae / baseline_mae,
        'model_p90_absolute_error_minutes': float(np.quantile(model_error, 0.9)),
        'baseline_p90_absolute_error_minutes': float(np.quantile(baseline_error, 0.9)),
        'validation_pickup_dates': days,
        'paired_date_bootstrap_95_minutes': interval,
    }


def run(project_root, output):
    output.mkdir(parents=True, exist_ok=True)
    assert not (output / 'Plan.json').exists(), 'Use a fresh output directory for each replay.'
    samples = {month: project_root / 'development' / f'sample_2025_{month:02d}.parquet' for month in MONTHS}
    contrast = project_root / 'contrasts_2026-10-25'
    prior_plan = json.loads((contrast / 'plan.json').read_text())
    assert BOOSTER == prior_plan['model_configuration']
    assert FEATURES == json.loads((project_root / 'development/plan.json').read_text())['features']
    sources = [*samples.values(), contrast / 'plan.json', contrast / 'summary.json',
               contrast / 'validation_predictions.parquet', project_root / 'development/plan.json']
    fingerprints = {str(path.relative_to(project_root)): sha(path) for path in sources}
    for path in samples.values():
        relative = str(path.relative_to(project_root))
        assert fingerprints[relative] == prior_plan['input_sha256'][relative]

    # Freeze the analysis plan before reading the data tables or fitting a model.
    plan = {
        'created_utc': now(),
        'scope': 'Development replay of saved January–May 2025 samples',
        'source_files_sha256': fingerprints,
        'script_sha256': sha(Path(__file__)),
        'folds': [{'training_pickup_months': list(range(1, m)), 'validation_pickup_month': m}
                  for m in range(2, 6)],
        'training_label_cutoff': 'Both pickup and drop-off must precede the first instant of the validation month.',
        'features': FEATURES,
        'categorical_features': ROUTE,
        'target': 'Trip duration in minutes, derived from drop-off minus pickup.',
        'booster_parameters': BOOSTER,
        'booster_prediction_rule': 'Clip at zero, as in the October 25 comparison.',
        'baseline_fallbacks': [{'level': label, 'keys': keys, 'minimum_training_support': minimum}
                               for label, keys, minimum in BASELINE_LEVELS] + [{'level': 'global'}],
        'paired_date_bootstrap': {'draws': BOOTSTRAP_DRAWS, 'seed': BOOTSTRAP_SEED,
                                  'quantity': 'Trip-weighted model minus baseline MAE within each fold'},
        'selection': 'Report all four folds with identical method settings. The May-selected configuration is fixed for this development replay.',
        'input_scope': 'Read only the five listed development samples and the listed existing May comparison artifacts.',
    }
    save_json(output / 'Plan.json', plan)
    frames = {}
    for month, path in samples.items():
        frame = pd.read_parquet(path, columns=[PICKUP, DROPOFF, *FEATURES, TARGET])
        audit_sample(frame, month)
        frames[month] = add_time_groups(frame)
    fold_results, saved_predictions = [], []
    with threadpool_limits(limits=2):
        for month in range(2, 6):
            cutoff = pd.Timestamp(year=2025, month=month, day=1)
            candidate_train = pd.concat([frames[m] for m in range(1, month)], ignore_index=True)
            train = candidate_train.loc[candidate_train[DROPOFF].lt(cutoff)]
            valid = frames[month]
            assert train[PICKUP].max() < cutoff <= valid[PICKUP].min()
            assert train[DROPOFF].max() < cutoff
            overlap = pd.MultiIndex.from_frame(train[TRIP_KEY]).intersection(pd.MultiIndex.from_frame(valid[TRIP_KEY]))
            assert overlap.empty
            base_pred, levels, support = baseline_predict(train, valid)
            model = HistGradientBoostingRegressor(**BOOSTER, categorical_features=[f in ROUTE for f in FEATURES])
            start = time.perf_counter()
            model.fit(train[FEATURES], train[TARGET])
            seconds = time.perf_counter() - start
            pred = np.maximum(model.predict(valid[FEATURES]), 0)
            assert np.isfinite(pred).all() and np.isfinite(base_pred).all()
            route_counts = valid[ROUTE].join(train.groupby(ROUTE).size().rename('support'), on=ROUTE)['support'].fillna(0).astype(int)
            result = {
                'validation_month': f'2025-{month:02d}',
                'training_pickup_months': list(range(1, month)),
                'candidate_training_trips': len(candidate_train),
                'training_trips': len(train),
                'training_labels_purged_at_cutoff': len(candidate_train) - len(train),
                'validation_trips': len(valid),
                'overlapping_trip_keys': len(overlap),
                'latest_training_pickup': train[PICKUP].max().isoformat(),
                'latest_training_dropoff': train[DROPOFF].max().isoformat(),
                'earliest_validation_pickup': valid[PICKUP].min().isoformat(),
                'validation_cutoff': cutoff.isoformat(),
                'booster_fit_seconds': seconds,
                'unseen_validation_routes': int(route_counts.eq(0).sum()),
                'baseline_fallback_counts': {str(k): int(v) for k, v in pd.Series(levels).value_counts().items()},
                **score(pred, base_pred, valid),
            }
            table = valid[[PICKUP, *FEATURES, TARGET]].copy()
            table['sample_row'] = np.arange(len(valid))
            table['booster'] = pred
            table['baseline'] = base_pred
            table['baseline_level'] = levels
            table['baseline_training_support'] = support
            table['training_route_count'] = route_counts.to_numpy()
            saved_predictions.append(table)
            fold_results.append(result)
            print(json.dumps(result), flush=True)

    old = pd.read_parquet(contrast / 'validation_predictions.parquet', columns=[
        PICKUP, *FEATURES, TARGET, 'boosting_leaves31', 'route_block_weekend_median'])
    may = saved_predictions[-1]
    for field in [PICKUP, *FEATURES, TARGET]:
        assert np.array_equal(old[field], may[field]), field
    old_summary = json.loads((contrast / 'summary.json').read_text())
    may_comparison = {
        'same_validation_rows_and_order': True,
        'oct25_model_mae_minutes': old_summary['metrics']['boosting_leaves31']['mae_minutes'],
        'oct25_baseline_mae_minutes': old_summary['metrics']['route_block_weekend_median']['mae_minutes'],
        'current_minus_oct25_model_mae_minutes': fold_results[-1]['model_mae_minutes'] - old_summary['metrics']['boosting_leaves31']['mae_minutes'],
        'current_minus_oct25_baseline_mae_minutes': fold_results[-1]['baseline_mae_minutes'] - old_summary['metrics']['route_block_weekend_median']['mae_minutes'],
        'max_abs_model_prediction_change_minutes': float(np.max(np.abs(may['booster'] - old['boosting_leaves31']))),
        'max_abs_baseline_prediction_change_minutes': float(np.max(np.abs(may['baseline'] - old['route_block_weekend_median']))),
        'training_labels_purged_at_may_cutoff': fold_results[-1]['training_labels_purged_at_cutoff'],
    }
    if not may_comparison['training_labels_purged_at_may_cutoff']:
        assert may_comparison['max_abs_model_prediction_change_minutes'] < 1e-9
        assert may_comparison['max_abs_baseline_prediction_change_minutes'] < 1e-9
    assert fingerprints == {str(path.relative_to(project_root)): sha(path) for path in sources}
    pd.concat(saved_predictions, ignore_index=True).to_parquet(output / 'Fold_Predictions.parquet', index=False)
    save_json(output / 'Results.json', {
        'status': 'completed_four_development_folds',
        'completed_utc': now(),
        'folds': fold_results,
        'may_comparison_to_october_25': may_comparison,
        'source_hashes_unchanged': True,
        'environment': {'python': sys.version.split()[0], 'platform': platform.platform(),
                        'numpy': np.__version__, 'pandas': pd.__version__, 'scikit_learn': sklearn.__version__,
                        'numeric_threads': 2},
    })


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    run(args.project_root.resolve(), args.out.resolve())
