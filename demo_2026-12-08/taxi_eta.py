#!/usr/bin/env python3
"""Pre-trip taxi travel-time estimator for Manhattan (CS441 final project, command-line demo).

The tool fits the final model M3 with the settings frozen for the June 2025 test:
  - histogram gradient boosting, L1 (absolute-error) loss, 31 leaves, 250 iterations, learning rate 0.1;
  - pickup and drop-off zones as native categorical features; the other features are hour, weekday and month;
  - training data: the January-May 2025 development samples, keeping trips whose drop-off precedes June 1, 2025.
It then answers queries.

  python3.12 -I -B taxi_eta.py --pickup "Midtown Center" --dropoff "Upper East Side South" --when "2025-06-10 17:30"
  python3.12 -I -B taxi_eta.py --verify   # refit; compare with the stored June test predictions of M3

The tool reads files only. It never writes into taxi/ or final_2026-11-21/.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
TAXI = PROJECT / 'taxi'
FINAL_RUN = PROJECT / 'final_2026-11-21' / 'plan' / 'final_run'
sys.path.insert(0, str(TAXI / '.runtime'))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingRegressor  # noqa: E402
from threadpoolctl import threadpool_limits  # noqa: E402

ROUTE = ['PULocationID', 'DOLocationID']
FEATURES = [*ROUTE, 'hour', 'weekday', 'month']
TARGET = 'duration_minutes'
BOOSTER = {'loss': 'absolute_error', 'max_leaf_nodes': 31, 'max_iter': 250,
           'learning_rate': 0.1, 'early_stopping': False, 'random_state': 441}
THREADS = 2
LOW_SUPPORT = 5            # the minimum route support of the route-median baselines
CUTOFF = pd.Timestamp('2025-06-01')
DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


def load_zones():
    zones = pd.read_csv(TAXI / 'data/raw/taxi_zone_lookup.csv')
    zones = zones.loc[zones['Borough'].eq('Manhattan'), ['LocationID', 'Zone']]
    return {int(i): str(z) for i, z in zip(zones['LocationID'], zones['Zone'])}


def load_training():
    frames = [pd.read_parquet(TAXI / f'development/sample_2025_{m:02d}.parquet') for m in range(1, 6)]
    candidates = pd.concat(frames, ignore_index=True)
    return candidates.loc[candidates['tpep_dropoff_datetime'].lt(CUTOFF).to_numpy()].reset_index(drop=True)


def fit(train):
    model = HistGradientBoostingRegressor(**BOOSTER, categorical_features=[f in ROUTE for f in FEATURES])
    start = time.perf_counter()
    with threadpool_limits(limits=THREADS):
        model.fit(train[FEATURES], train[TARGET])
    return model, time.perf_counter() - start


def predict(model, frame):
    with threadpool_limits(limits=THREADS):
        return np.maximum(model.predict(frame[FEATURES]), 0)


def resolve_zone(text, zones):
    text = text.strip()
    if text.isdigit() and int(text) in zones:
        return int(text)
    exact = [i for i, z in zones.items() if z.lower() == text.lower()]
    if len(exact) == 1:
        return exact[0]
    partial = [i for i, z in zones.items() if text.lower() in z.lower()]
    if len(partial) == 1:
        return partial[0]
    choices = ', '.join(f'{zones[i]} ({i})' for i in partial[:8]) or 'none'
    sys.exit(f'Zone "{text}" is not a unique Manhattan taxi zone. Matches: {choices}')


def query(args):
    zones = load_zones()
    pickup, dropoff = resolve_zone(args.pickup, zones), resolve_zone(args.dropoff, zones)
    when = pd.Timestamp(args.when)
    train = load_training()
    model, seconds = fit(train)
    row = pd.DataFrame({'PULocationID': [pickup], 'DOLocationID': [dropoff], 'hour': [when.hour],
                        'weekday': [when.dayofweek], 'month': [when.month]}).astype('int64')
    estimate = float(predict(model, row)[0])
    support = int((train['PULocationID'].eq(pickup) & train['DOLocationID'].eq(dropoff)).sum())
    print(f'Pickup    {zones[pickup]} (zone {pickup})')
    print(f'Dropoff   {zones[dropoff]} (zone {dropoff})')
    print(f'Depart    {DAYS[when.dayofweek]} {when:%Y-%m-%d %H:%M}')
    print(f'Estimate  {estimate:.1f} min   (model M3, fitted on {len(train):,} trips, Jan-May 2025, in {seconds:.1f} s)')
    note = '' if support >= LOW_SUPPORT else '   LOW SUPPORT: estimate leans on zone-level patterns'
    trips = 'trip' if support == 1 else 'trips'
    print(f'Support   {support:,} training {trips} on this zone pair{note}')


def verify(args):
    train = load_training()
    model, seconds = fit(train)
    stored = pd.read_parquet(FINAL_RUN / 'Test_Predictions.parquet')
    mine = predict(model, stored)
    diff = np.abs(mine - stored['boosting_leaves31'].to_numpy())
    support = train.groupby(ROUTE).size()
    keys = pd.MultiIndex.from_frame(stored[ROUTE])
    route_count = support.reindex(keys, fill_value=0).to_numpy()
    record = {
        'checked': pd.Timestamp.now(tz='America/Chicago').isoformat(timespec='seconds'),
        'training_rows': int(len(train)),
        'expected_training_rows_frozen_plan': 124989,
        'fit_seconds': round(seconds, 2),
        'june_trips_compared': int(len(stored)),
        'max_abs_difference_minutes': float(diff.max()),
        'identical_predictions': bool(np.array_equal(mine, stored['boosting_leaves31'].to_numpy())),
        'route_support_equals_stored_training_route_count': bool(
            np.array_equal(route_count, stored['training_route_count'].to_numpy())),
        'stored_file': str((FINAL_RUN / 'Test_Predictions.parquet').relative_to(PROJECT)),
    }
    print(json.dumps(record, indent=2))
    if args.write:
        (HERE / 'Verification.json').write_text(json.dumps(record, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--pickup')
    parser.add_argument('--dropoff')
    parser.add_argument('--when', help='departure time, e.g. "2025-06-10 17:30"')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--write', action='store_true', help='with --verify: save Verification.json here')
    args = parser.parse_args()
    if args.verify:
        verify(args)
    elif args.pickup and args.dropoff and args.when:
        query(args)
    else:
        parser.error('give --pickup, --dropoff and --when, or --verify')


if __name__ == '__main__':
    main()
