"""Pick two June 2025 test trips for the video's input/output examples and demo, by a fixed rule.

A: weekday (Mon-Fri) 17:00-17:59 pickup on a route with at least 200 training trips.
B: a route with 1-4 training trips (low support).
In each group, take the trip whose M3 absolute error is closest to the group's median M3 absolute error
(ties: earliest pickup), so the examples are typical rather than best cases. Reads files only.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
sys.path.insert(0, str(PROJECT / 'taxi' / '.runtime'))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

zones = pd.read_csv(PROJECT / 'taxi/data/raw/taxi_zone_lookup.csv').set_index('LocationID')['Zone']
p = pd.read_parquet(PROJECT / 'final_2026-11-21/plan/final_run/Test_Predictions.parquet')
p['err_m3'] = (p['boosting_leaves31'] - p['duration_minutes']).abs()
p['err_b4'] = (p['route_block_weekend_median'] - p['duration_minutes']).abs()
groups = {
    'A_busy_route_weekday_17h': p[(p.weekday <= 4) & (p.hour == 17) & (p.training_route_count >= 200)],
    'B_low_support_route_1_to_4_trips': p[p.training_route_count.between(1, 4)],
}
DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
out = {}
for name, g in groups.items():
    med = float(g['err_m3'].median())
    g = g.assign(gap=(g['err_m3'] - med).abs()).sort_values(['gap', 'tpep_pickup_datetime'])
    r = g.iloc[0]
    out[name] = {
        'group_trips': int(len(g)),
        'group_mae_m3': round(float(g['err_m3'].mean()), 3),
        'group_mae_b4': round(float(g['err_b4'].mean()), 3),
        'group_median_abs_error_m3': round(med, 3),
        'pickup_time': str(r['tpep_pickup_datetime']),
        'weekday': DAYS[int(r['weekday'])],
        'hour': int(r['hour']),
        'pickup_zone': f"{zones[int(r['PULocationID'])]} ({int(r['PULocationID'])})",
        'dropoff_zone': f"{zones[int(r['DOLocationID'])]} ({int(r['DOLocationID'])})",
        'route_training_trips': int(r['training_route_count']),
        'actual_minutes': round(float(r['duration_minutes']), 1),
        'm3_minutes': round(float(r['boosting_leaves31']), 1),
        'b4_minutes': round(float(r['route_block_weekend_median']), 1),
        'b4_fallback_level': str(r['baseline_level']),
        'm3_abs_error': round(float(r['err_m3']), 1),
        'b4_abs_error': round(float(r['err_b4']), 1),
    }
print(json.dumps(out, indent=2))
(HERE / 'Demo_Examples.json').write_text(json.dumps({'rule': __doc__.strip(), 'examples': out}, indent=2) + '\n')
