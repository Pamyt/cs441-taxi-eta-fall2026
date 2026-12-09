#!/usr/bin/env python3
"""Held-out June 2025 evaluation for the CS441 Manhattan taxi travel-time project.

This script implements Final_Evaluation_Plan.md in the same folder (revised on November 21, 2026 after the staff
feedback on the proposal was read, and again on November 21 after the plan review; binding only once frozen).

Subcommands
  preview             Describe the final training sets from the saved development samples only.
  dry-run             Run the complete pipeline with May 2025 standing in for the test month.
  freeze              Write FROZEN.json after the plan's status line has been changed to FROZEN. The plan must equal
                      the plan of a completed dry run of this exact script, apart from the status line.
  record-test-source  After freezing: hash the copy of the June 2025 file in test_data/ and check it against the
                      size and SHA-256 recorded when the file was downloaded.
  final               Run the June 2025 evaluation once (requires FROZEN.json and the recorded file; refuses if a
                      completed final run exists anywhere in this folder).

The June 2025 file was downloaded on 2026-11-21 (about 07:59 CST), before freezing, and is sealed unopened in
../../final_test_data_2026-11-21/. Only record-test-source, final and a re-freeze read June bytes, and only from the
copy in test_data/, which the plan allows to be made only after freezing; record-test-source and freeze only hash
them. preview and dry-run never touch the June file.

Re-freezing after a technical failure (plan Section 7): rename FROZEN.json to FROZEN_superseded_<n>.json, fix only the
technical cause, run a new dry run of the fixed script, and freeze again. A re-freeze accepts the existing June copy
only when it matches Test_Source_Record.json, that record was written after one of the superseded freezes, and the
size and SHA-256 equal the download record.

The script never downloads anything and blocks network connections in its own process.
Run it with the project runtime, for example:
  /opt/homebrew/bin/python3.12 -I -B run_final_evaluation.py dry-run --out dry_run_<date>
"""
import argparse
import hashlib
import json
import platform
import re
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Offline guard: any attempt to open a network connection from this process fails.
# ---------------------------------------------------------------------------
def _network_blocked(*_args, **_kwargs):
    raise RuntimeError('run_final_evaluation.py works offline; a network connection attempt was blocked.')


class _OfflineSocket(socket.socket):
    def connect(self, *_args, **_kwargs):
        _network_blocked()

    def connect_ex(self, *_args, **_kwargs):
        _network_blocked()


socket.socket = _OfflineSocket
socket.create_connection = _network_blocked
socket.getaddrinfo = _network_blocked


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------
SCRIPT = Path(__file__).resolve()
HERE = SCRIPT.parent                                   # Final_Project/final_2026-11-21/plan
PROJECT_ROOT = HERE.parents[1]                         # Final_Project
DEFAULT_TAXI_ROOT = PROJECT_ROOT / 'taxi'              # development samples and stored results (read only)
DEFAULT_PLAN_NAME = 'Final_Evaluation_Plan.md'
FROZEN_FILE = HERE / 'FROZEN.json'
TEST_RECORD_FILE = HERE / 'Test_Source_Record.json'
PREVIEW_FILE = HERE / 'Training_Set_Preview.json'
TEST_DATA_DIR = HERE / 'test_data'
DEFAULT_OUT = {'dry-run': HERE / 'dry_run', 'final': HERE / 'final_run'}

# ---------------------------------------------------------------------------
# Data definition (identical to run_development.py and the rolling validation)
# ---------------------------------------------------------------------------
YEAR = 2025
FINAL_TEST_MONTH = 6
DRY_RUN_TEST_MONTH = 5
DEVELOPMENT_MONTHS = (1, 2, 3, 4, 5)
ANCHOR_TRAINING_MONTHS = (1, 2, 3, 4)
SOURCE_PAGE = 'https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page'
URL_PATTERN = 'https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_{year}-{month:02d}.parquet'
TEST_FILE_NAME = f'yellow_tripdata_{YEAR}-{FINAL_TEST_MONTH:02d}.parquet'
TEST_FILE_URL = URL_PATTERN.format(year=YEAR, month=FINAL_TEST_MONTH)
TEST_FILE_PATH = TEST_DATA_DIR / TEST_FILE_NAME        # the copy read by the final run; made only after freezing
SEALED_TEST_FILE = PROJECT_ROOT / 'final_test_data_2026-11-21' / TEST_FILE_NAME
# Recorded when the file was downloaded (final_test_data_2026-11-21/README_SEALED.txt). Fixed in the plan.
TEST_FILE_DOWNLOAD_RECORD = {
    'name': TEST_FILE_NAME,
    'url': TEST_FILE_URL,
    'bytes': 73542954,
    'sha256': '1bea7f5b09c744414451fa7fef09fbc5a393ffb1621c859be6ba0df23a14e1b6',
    'downloaded': '2026-11-21, about 07:59 CST, with the student\'s approval, before this plan was frozen',
    'sealed_location': 'final_test_data_2026-11-21/yellow_tripdata_2025-06.parquet (read-only, never opened)',
    'recorded_in': 'final_test_data_2026-11-21/README_SEALED.txt',
}

PICKUP = 'tpep_pickup_datetime'
DROPOFF = 'tpep_dropoff_datetime'
RAW_COLUMNS = [PICKUP, DROPOFF, 'PULocationID', 'DOLocationID']
ROUTE = ['PULocationID', 'DOLocationID']
FEATURES = [*ROUTE, 'hour', 'weekday', 'month']
TARGET = 'duration_minutes'
TRIP_KEY = [PICKUP, DROPOFF, *ROUTE]
SAMPLE_SIZE = 25000
SAMPLING_BATCH_ROWS = 150000
SAMPLING_SEED_BASE = 44100            # seed = 44100 + month, as in development
MAX_DURATION_MINUTES = 180
PEAK_HOURS = (7, 8, 9, 16, 17, 18, 19)

# ---------------------------------------------------------------------------
# Models (settings fixed during development; nothing is tuned here)
# ---------------------------------------------------------------------------
BOOSTER = {'loss': 'absolute_error', 'max_leaf_nodes': 31, 'max_iter': 250,
           'learning_rate': 0.1, 'early_stopping': False, 'random_state': 441}
RIDGE_ALPHA = 1
NUMERIC_THREADS = 2
MEDIAN_BASELINES = {
    'route_median': [('route', ROUTE, 5)],
    'route_hour_median': [('route_hour', [*ROUTE, 'hour'], 5), ('route', ROUTE, 5)],
    'route_block_weekend_median': [('route_block_weekend', [*ROUTE, 'hour_block', 'weekend'], 10),
                                   ('route_block', [*ROUTE, 'hour_block'], 10),
                                   ('route', ROUTE, 5)],
}
FEATURE_CONTROLS = {
    'zones_only': ['PULocationID', 'DOLocationID'],
    'no_destination': ['PULocationID', 'hour', 'weekday', 'month'],
    'no_origin': ['DOLocationID', 'hour', 'weekday', 'month'],
    'no_month': ['PULocationID', 'DOLocationID', 'hour', 'weekday'],
}
MAIN_MODELS = ['global_median', 'route_median', 'route_hour_median', 'route_block_weekend_median',
               'ridge', 'boosting_leaves15', 'boosting_leaves31']
PRIMARY_MODEL = 'boosting_leaves31'
PRIMARY_COMPARATOR = 'route_block_weekend_median'
# Pre-specified secondary comparison (plan Section 6.3): the primary model against the same model without month.
SECONDARY_MONTH_MODEL = 'no_month'
# Exploratory cyclical baseline (plan Sections 4 and 6.5): the route's median for the same hour of the week
# (168 weekly slots) when at least 10 training trips support it, otherwise the primary comparator's back-off chain.
CYCLICAL_BASELINE = 'route_hour_of_week_median'
CYCLICAL_LEVELS = [('route_hour_of_week', [*ROUTE, 'hour_of_week'], 10), *MEDIAN_BASELINES[PRIMARY_COMPARATOR]]
# Exploratory pooled weekly-cycle baseline (plan Sections 4 and 6.5, added after the plan review on November 21):
# the route median baseline (route with at least 5 training trips, otherwise the global median) times a city-wide
# factor for the trip's hour of the week. The factor of a slot is the median, over all training trips in that slot,
# of duration divided by the trip's route-median prediction; a slot with fewer than 10 training trips uses factor 1.
# Every trip uses the factor, so the weekly cycle is pooled across routes.
WEEKLY_FACTOR_BASELINE = 'route_median_weekly_factor'
WEEKLY_FACTOR_BASE = 'route_median'
WEEKLY_FACTOR_MIN_TRIPS = 10
HOURS_OF_WEEK = 168
# Exploratory January-April no-month fit (plan Section 6.5): the reviewer's setting of question F1.
ANCHOR_NO_MONTH = 'anchor_no_month'
# Exploratory June learning curve (plan Sections 3 and 6.5): nested random subsets of the primary training rows,
# drawn separately within each pickup month with the October 25 procedure; the full set (1/1) is the primary fit.
LEARNING_CURVE_FRACTIONS = ((1, 4), (1, 2))
LEARNING_CURVE_SEEDS = (441, 442, 443)
DISPLAY = {
    'global_median': 'Global median',
    'route_median': 'Route median',
    'route_hour_median': 'Route + hour median',
    'route_block_weekend_median': 'Route + 3-hour block + weekend median',
    'ridge': 'Ridge, one-hot inputs',
    'boosting_leaves15': 'Boosting, 15 leaves',
    'boosting_leaves31': 'Boosting, 31 leaves',
    'zones_only': 'Boosting, zones only',
    'no_destination': 'Boosting, without destination zone',
    'no_origin': 'Boosting, without pickup zone',
    'no_month': 'Boosting, without month',
    'route_hour_of_week_median': 'Route + hour-of-week median (cyclical)',
    'route_median_weekly_factor': 'Route median x city-wide hour-of-week factor (pooled weekly cycle)',
    'anchor_boosting_leaves31': 'Boosting, 31 leaves, January-April training',
    'anchor_route_block_weekend_median': 'Route + block + weekend median, January-April training',
    'anchor_no_month': 'Boosting, without month, January-April training',
}

# ---------------------------------------------------------------------------
# Statistics and pre-specified criteria
# ---------------------------------------------------------------------------
ALPHA = 0.05
BOOTSTRAP_DRAWS = 10000
BOOTSTRAP_SEED = 4411025               # same seed as the October 25 and November 9 analyses
TRIP_BOOTSTRAP_CHUNK = 100
TARGET_MAE_MAX_MINUTES = 5.0           # proposal, item 3b
TARGET_RELATIVE_REDUCTION = 0.10       # proposal, item 3b
REPRODUCTION_TOLERANCE = 1e-9

# ---------------------------------------------------------------------------
# Recorded inputs. Hashes are copied from development/source_manifest.json, contrasts_2026-10-25/plan.json,
# rolling_validation_2026-11-09/Plan.json and Package_Manifest.json, and are cross-checked against those files
# at run time.
# ---------------------------------------------------------------------------
PINNED_VERSIONS = {'numpy': '2.2.6', 'pandas': '2.2.3', 'pyarrow': '21.0.0', 'scikit-learn': '1.7.2',
                   'scipy': '1.18.1', 'threadpoolctl': '3.7.0'}
RECORDED_SHA256 = {
    'development/sample_2025_01.parquet': '6f577d4b7d189d5e84ddfb5c966c91f5f2ee354af6931183caf68688a540f411',
    'development/sample_2025_02.parquet': 'f2bd75d435c3a29b2f1a4fc47e9784d412879e15da4004b1e9b68310ccc10aae',
    'development/sample_2025_03.parquet': '50a40c9460da0612b4a1414237631fe01fe81397721c37dc9128a68da499674d',
    'development/sample_2025_04.parquet': '6f6ab1200f720bbcc97d8a67c46fc0623758dd2cf757ba1760ea9e48f9468e56',
    'development/sample_2025_05.parquet': '0cf3cbe507c14449623acf97da49948cb745cd26f5b8225ce5dd5a3125dc820a',
    'development/validation_predictions.parquet': '7bf8e411d7611fe14617eea65180e384a1c7d2ad1d660c1ae5b03084db551390',
    'contrasts_2026-10-25/validation_predictions.parquet': 'df9be9b05b080eb2917af25d2d531bedfa291a8426ce6371d317b897b6856582',
    'contrasts_2026-10-25/training_subsets.json': '866fe80a5de321eea8698f1dcc3cc685f947c00899a5a077dc0c69de7f359c3f',
    'data/raw/taxi_zone_lookup.csv': '1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed',
}
DRY_RUN_RAW = {'path': 'data/raw/yellow_tripdata_2025-05.parquet', 'bytes': 77837865,
               'sha256': '7ef46bcd0fceee7f8c0bb38a532be05bceefabb512d4bb0b32a7727dd862b15c'}
# The report draft's Table 2 pairwise tests on May (relative to Final_Project/). Read only by the dry run, to check
# that table2_family() reproduces the Table 2 method exactly on the stored development predictions.
TABLE2_MAY_PAIRWISE = {'path': 'final_report_draft_2026-11-16/report/generated/pairwise_tests_may.csv',
                       'sha256': '546cad3d0f18b9db6ca354fa30bd42dd6a3f7ae564b71eeca7f1db9846633d2c'}
# Final training-set sizes under the plan, computed with `preview` from the development samples.
EXPECTED_FINAL_TRAINING = {'primary_rows': 124989, 'primary_purged_at_cutoff': 11,
                           'anchor_rows': 100000, 'anchor_purged_at_cutoff': 0,
                           'learning_curve_rows': {'1/4': 31247, '1/2': 62494}}

DRY_RUN_LABEL = ('DRY RUN - May 2025 development data stand in for the June 2025 test month. '
                 'These are development numbers, not test results. No June 2025 data were read.')
FINAL_LABEL = 'FINAL - held-out evaluation on the June 2025 test month under the frozen plan.'


class Refusal(Exception):
    """A precondition of the plan is not met; the run stops before reading anything further."""


# ---------------------------------------------------------------------------
# Small helpers (standard library only)
# ---------------------------------------------------------------------------
def now_utc():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def save_json(path, value):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, default=str) + '\n')
    temporary.replace(path)


def first_status_line(text):
    for line in text.splitlines():
        if line.strip().startswith('Status:'):
            return line.strip()
    return None


def plan_sha256_without_status_line(path):
    """SHA-256 of the plan's bytes with its first status line removed (the only line that freezing may change)."""
    lines = Path(path).read_bytes().split(b'\n')
    for index, line in enumerate(lines):
        if line.strip().startswith(b'Status:'):
            del lines[index]
            break
    return hashlib.sha256(b'\n'.join(lines)).hexdigest()


def utc_epoch(text):
    """Seconds since the epoch for an ISO-8601 time with an offset; None if it cannot be parsed."""
    try:
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return None


class Log:
    def __init__(self, path=None):
        self.path = path

    def __call__(self, *parts):
        line = ' '.join(str(part) for part in parts)
        print(line, flush=True)
        if self.path is not None:
            with self.path.open('a') as handle:
                handle.write(line + '\n')


# ---------------------------------------------------------------------------
# Freeze marker and test-source record (standard library only, checked first)
# ---------------------------------------------------------------------------
def check_freeze(required):
    """Return the freeze status; raise Refusal when required and anything is missing or changed."""
    status = {'marker_file': FROZEN_FILE.name, 'present': FROZEN_FILE.exists(),
              'current_script_sha256': sha256(SCRIPT)}
    default_plan = HERE / DEFAULT_PLAN_NAME
    if default_plan.exists():
        status['current_default_plan_sha256'] = sha256(default_plan)
        status['current_default_plan_status_line'] = first_status_line(default_plan.read_text())
    problems = []
    if not status['present']:
        problems.append('FROZEN.json not found: the plan has not been frozen. Freezing is a separate, recorded step '
                        '(README.md, section "Freezing and running").')
    else:
        try:
            marker = json.loads(FROZEN_FILE.read_text())
        except json.JSONDecodeError:
            marker = {}
            problems.append('FROZEN.json is not valid JSON.')
        if not isinstance(marker, dict):
            marker = {}
            problems.append('FROZEN.json is not a JSON object.')
        status['marker'] = marker
        plan_name = marker.get('plan_file', '')
        plan = HERE / plan_name
        if Path(plan_name).name != plan_name or not plan.is_file():
            problems.append(f'Plan file named in FROZEN.json is not a file in this folder: {plan_name!r}')
        else:
            if sha256(plan) != marker.get('plan_sha256'):
                problems.append(f'{plan_name} changed after freezing (SHA-256 differs from FROZEN.json).')
            line = first_status_line(plan.read_text()) or ''
            if not line.startswith('Status: FROZEN'):
                problems.append(f'The first status line of {plan_name} does not start with "Status: FROZEN".')
        if status['current_script_sha256'] != marker.get('script_sha256'):
            problems.append('run_final_evaluation.py changed after freezing (SHA-256 differs from FROZEN.json).')
    status['valid'] = not problems
    status['problems'] = problems
    if required and problems:
        raise Refusal(' '.join(problems))
    return status


def verify_test_source(marker):
    """Final mode: the June copy must exist and match both Test_Source_Record.json and the download record, and the
    record must have been written after a freeze: this one, or the superseded freeze that this re-freeze names."""
    if not TEST_RECORD_FILE.exists():
        raise Refusal('Test_Source_Record.json not found. Copy the sealed June file into test_data/ and run '
                      '`record-test-source` first (README.md).')
    record = json.loads(TEST_RECORD_FILE.read_text())
    if record.get('name') != TEST_FILE_NAME:
        raise Refusal(f'Test_Source_Record.json names {record.get("name")!r}, not {TEST_FILE_NAME}.')
    recorded, record_freeze = utc_epoch(record.get('recorded_utc')), utc_epoch(record.get('frozen_utc'))
    if recorded is None or record_freeze is None or recorded <= record_freeze:
        raise Refusal('Test_Source_Record.json was not written after a freeze (recorded_utc, frozen_utc).')
    accepted = {marker.get('frozen_utc')}
    refreeze = marker.get('refreeze') or {}
    if refreeze.get('test_source_record_frozen_utc'):
        accepted.add(refreeze['test_source_record_frozen_utc'])
    if record.get('frozen_utc') not in accepted:
        raise Refusal('Test_Source_Record.json belongs to a freeze that FROZEN.json does not name.')
    if not TEST_FILE_PATH.is_file():
        raise Refusal(f'Test file not found: {TEST_FILE_PATH}')
    actual = {'bytes': TEST_FILE_PATH.stat().st_size, 'sha256': sha256(TEST_FILE_PATH)}
    if actual['bytes'] != record.get('bytes') or actual['sha256'] != record.get('sha256'):
        raise Refusal('The June file differs from Test_Source_Record.json (size or SHA-256).')
    if (actual['bytes'] != TEST_FILE_DOWNLOAD_RECORD['bytes']
            or actual['sha256'] != TEST_FILE_DOWNLOAD_RECORD['sha256']):
        raise Refusal('The June file differs from the size and SHA-256 recorded at download (plan Section 2).')
    return {'path': str(TEST_FILE_PATH), **actual, 'record': record,
            'matches_download_record': True, 'download_record': TEST_FILE_DOWNLOAD_RECORD,
            'recorded_after_freeze': True, 'record_written_after_freeze_utc': record['frozen_utc'],
            'record_belongs_to_superseded_freeze': record['frozen_utc'] != marker.get('frozen_utc')}


def completed_final_runs():
    """Every Completed.json under this folder that belongs to a final run (an unreadable one counts as final)."""
    found = []
    for path in sorted(HERE.rglob('Completed.json')):
        try:
            is_final = json.loads(path.read_text()).get('run_mode') == 'FINAL'
        except (OSError, ValueError, AttributeError):
            is_final = True
        if is_final:
            found.append(str(path.relative_to(HERE)))
    return found


# ---------------------------------------------------------------------------
# Scientific stack (imported only after the cheap gates have passed)
# ---------------------------------------------------------------------------
def load_stack(taxi):
    if sys.version_info[:2] != (3, 12):
        raise Refusal('Use the project runtime (Python 3.12 with taxi/.runtime, for example '
                      f'/opt/homebrew/bin/python3.12); this is Python {platform.python_version()}.')
    runtime = taxi / '.runtime'
    if runtime.is_dir() and str(runtime) not in sys.path:
        sys.path.insert(0, str(runtime))
    global np, pd, pq, scipy_stats, threadpool_limits
    global OneHotEncoder, make_pipeline, Ridge, HistGradientBoostingRegressor
    import numpy as np
    import pandas as pd
    import pyarrow
    import pyarrow.parquet as pq
    import scipy
    from scipy import stats as scipy_stats
    import sklearn
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder
    import threadpoolctl
    from threadpoolctl import threadpool_limits
    versions = {'python': platform.python_version(), 'platform': platform.platform(),
                'numpy': np.__version__, 'pandas': pd.__version__, 'pyarrow': pyarrow.__version__,
                'scikit-learn': sklearn.__version__, 'scipy': scipy.__version__,
                'threadpoolctl': threadpoolctl.__version__, 'numeric_threads': NUMERIC_THREADS}
    mismatched = {k: (versions[k], v) for k, v in PINNED_VERSIONS.items() if versions[k] != v}
    if mismatched:
        raise Refusal(f'Library versions differ from development (found, expected): {mismatched}')
    return versions


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def verify_development_inputs(taxi):
    if not (taxi / 'development').is_dir():
        raise Refusal(f'taxi/development not found under {taxi}; pass --taxi-root.')
    found = {}
    for relative, expected in RECORDED_SHA256.items():
        path = taxi / relative
        if not path.is_file():
            raise Refusal(f'Missing development input: {relative}')
        found[relative] = sha256(path)
        if found[relative] != expected:
            raise Refusal(f'SHA-256 of {relative} differs from the development record.')
    manifest = {row['name']: row for row in json.loads((taxi / 'development/source_manifest.json').read_text())}
    contrast_plan = json.loads((taxi / 'contrasts_2026-10-25/plan.json').read_text())
    rolling_plan = json.loads((taxi / 'rolling_validation_2026-11-09/Plan.json').read_text())
    package = json.loads((taxi / 'Package_Manifest.json').read_text())['files']
    may = manifest['yellow_tripdata_2025-05.parquet']
    agree = (manifest['taxi_zone_lookup.csv']['sha256'] == RECORDED_SHA256['data/raw/taxi_zone_lookup.csv']
             and may['sha256'] == DRY_RUN_RAW['sha256'] and may['bytes'] == DRY_RUN_RAW['bytes']
             and all(RECORDED_SHA256[k] == v for k, v in contrast_plan['input_sha256'].items())
             and rolling_plan['source_files_sha256']['contrasts_2026-10-25/validation_predictions.parquet']
             == RECORDED_SHA256['contrasts_2026-10-25/validation_predictions.parquet']
             and 'contrasts_2026-10-25/training_subsets.json' in package
             and all(package[k]['sha256'] == v for k, v in RECORDED_SHA256.items() if k in package)
             and tuple(contrast_plan['size_plan']['subsample_seeds']) == LEARNING_CURVE_SEEDS
             and contrast_plan['model_configuration'] == BOOSTER)
    if not agree:
        raise Refusal('Hashes or settings embedded in this script disagree with the stored development records.')
    return {'sha256': found, 'embedded_hashes_agree_with_development_records': True}


def manhattan_zones(taxi):
    zones = pd.read_csv(taxi / 'data/raw/taxi_zone_lookup.csv')
    return set(zones.loc[zones.Borough.eq('Manhattan'), 'LocationID'].astype(int))


def audit_sample(frame, month, manhattan):
    duration = (frame[DROPOFF] - frame[PICKUP]).dt.total_seconds() / 60
    checks = {
        'rows_equal_sample_size': len(frame) == SAMPLE_SIZE,
        'no_missing_values': not frame.isna().any().any(),
        'pickup_in_nominal_month': bool(frame[PICKUP].dt.year.eq(YEAR).all() and frame[PICKUP].dt.month.eq(month).all()),
        'month_feature_consistent': bool(frame['month'].eq(month).all()),
        'hour_feature_consistent': bool(np.array_equal(frame['hour'], frame[PICKUP].dt.hour)),
        'weekday_feature_consistent': bool(np.array_equal(frame['weekday'], frame[PICKUP].dt.dayofweek)),
        'target_equals_dropoff_minus_pickup': bool(np.array_equal(frame[TARGET], duration)),
        'duration_finite_positive_at_most_180': bool(np.isfinite(duration).all() and duration.gt(0).all()
                                                     and duration.le(MAX_DURATION_MINUTES).all()),
        'both_zones_in_manhattan': bool(frame['PULocationID'].isin(manhattan).all()
                                        and frame['DOLocationID'].isin(manhattan).all()),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise Refusal(f'Sample for {YEAR}-{month:02d} failed checks: {failed}')
    return checks


def load_development_samples(taxi, manhattan):
    samples, audits = {}, {}
    for month in DEVELOPMENT_MONTHS:
        frame = pd.read_parquet(taxi / f'development/sample_{YEAR}_{month:02d}.parquet')
        audits[f'{YEAR}-{month:02d}'] = audit_sample(frame, month, manhattan)
        samples[month] = frame
    return samples, audits


def sample_month(raw_path, month, manhattan):
    """Draw the eligible-trip sample exactly as run_development.py did (same batches, seed and rules)."""
    rng = np.random.default_rng(SAMPLING_SEED_BASE + month)
    chosen = None
    stats = {'month': month, 'raw': 0, 'valid': 0}
    for batch in pq.ParquetFile(raw_path).iter_batches(batch_size=SAMPLING_BATCH_ROWS, columns=RAW_COLUMNS):
        frame = batch.to_pandas()
        stats['raw'] += len(frame)
        frame = frame.dropna(subset=RAW_COLUMNS)
        duration = (frame.tpep_dropoff_datetime - frame.tpep_pickup_datetime).dt.total_seconds() / 60
        valid = (frame.PULocationID.isin(manhattan) & frame.DOLocationID.isin(manhattan)
                 & frame.tpep_pickup_datetime.dt.year.eq(YEAR) & frame.tpep_pickup_datetime.dt.month.eq(month)
                 & duration.gt(0) & duration.le(MAX_DURATION_MINUTES) & np.isfinite(duration))
        frame = frame.loc[valid].copy()
        frame[TARGET] = duration.loc[valid]
        stats['valid'] += len(frame)
        frame['priority'] = rng.random(len(frame))
        chosen = pd.concat([chosen, frame], ignore_index=True) if chosen is not None else frame
        chosen = chosen.nsmallest(SAMPLE_SIZE, 'priority')
    chosen = chosen.sort_values(PICKUP).reset_index(drop=True)
    chosen['hour'] = chosen[PICKUP].dt.hour
    chosen['weekday'] = chosen[PICKUP].dt.dayofweek
    chosen['month'] = month
    for column in FEATURES:
        chosen[column] = chosen[column].astype('int64')
    chosen = chosen.drop(columns=['priority'])
    if len(chosen) != SAMPLE_SIZE:
        raise Refusal(f'Only {len(chosen)} eligible trips were found for {YEAR}-{month:02d}.')
    stats['sample'] = len(chosen)
    return chosen, stats


def add_time_groups(frame):
    return frame.assign(hour_block=frame['hour'] // 3, weekend=(frame['weekday'] >= 5).astype(int),
                        hour_of_week=frame['weekday'] * 24 + frame['hour'])


def build_training_set(samples, months, test_month):
    """Concatenate saved samples and keep trips whose drop-off precedes the test month (rolling rule)."""
    cutoff = pd.Timestamp(year=YEAR, month=test_month, day=1)
    candidates = pd.concat([samples[m] for m in months], ignore_index=True)
    keep = candidates[DROPOFF].lt(cutoff).to_numpy()
    train = candidates.loc[keep].reset_index(drop=True)
    purged = candidates.loc[~keep]
    info = {
        'pickup_months': [f'{YEAR}-{m:02d}' for m in months],
        'candidate_rows': int(len(candidates)),
        'rows': int(len(train)),
        'purged_at_cutoff': int(len(purged)),
        'purged_by_pickup_month': {f'{YEAR}-{int(k):02d}': int(v) for k, v in purged['month'].value_counts().sort_index().items()},
        'rows_by_pickup_month': {f'{YEAR}-{int(k):02d}': int(v) for k, v in train['month'].value_counts().sort_index().items()},
        'label_cutoff': cutoff.isoformat(),
        'latest_training_pickup': train[PICKUP].max().isoformat(),
        'latest_training_dropoff': train[DROPOFF].max().isoformat(),
    }
    return add_time_groups(train), info


def nested_subsets(train, seeds=LEARNING_CURVE_SEEDS, fractions=LEARNING_CURVE_FRACTIONS):
    """Nested random subsets drawn separately within each pickup month (the October 25 procedure).

    For each seed, one random permutation of each month's rows is drawn in month order; a subset takes the first
    floor(n_month * numerator / denominator) rows of every month's permutation, so smaller subsets are nested in
    larger ones. Applied to the original 100,000 January-April rows this gives the October 25 subsets exactly
    (checked in the reproduction gate)."""
    months = sorted(int(m) for m in train['month'].unique())
    subsets = {}
    for seed in seeds:
        rng = np.random.default_rng(seed)
        orders = {m: rng.permutation(train.index[train['month'].eq(m)].to_numpy()) for m in months}
        for numerator, denominator in fractions:
            subsets[(numerator, denominator, seed)] = np.concatenate(
                [orders[m][:len(orders[m]) * numerator // denominator] for m in months])
    return subsets


def lc_name(model, numerator, denominator, seed):
    return f'lc_{model}_{numerator}of{denominator}_seed{seed}'


def subsets_nested(subsets, rows):
    """True when, for every seed, each subset has distinct rows, lies inside the next larger one and inside rows."""
    ordered = sorted(LEARNING_CURVE_FRACTIONS, key=lambda fraction: fraction[0] / fraction[1])
    for seed in LEARNING_CURVE_SEEDS:
        chain = [subsets[(numerator, denominator, seed)] for numerator, denominator in ordered]
        if any(len(set(ids)) != len(ids) for ids in chain):
            return False
        if not all(set(small) <= set(large) for small, large in zip(chain, chain[1:])):
            return False
        if not set(chain[-1]) <= rows:
            return False
    return True


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
def hierarchical_median(train, test, levels, global_median):
    values = np.full(len(test), np.nan)
    assigned = np.full(len(test), 'global', dtype=object)
    support = np.zeros(len(test), dtype=int)
    for label, keys, minimum in levels:
        stats = train.groupby(keys)[TARGET].agg(['median', 'count'])
        match = test[keys].join(stats, on=keys, validate='many_to_one')
        use = np.isnan(values) & (match['count'].fillna(0).to_numpy() >= minimum)
        values[use] = match.loc[use, 'median']
        assigned[use] = label
        support[use] = match.loc[use, 'count']
    values[np.isnan(values)] = global_median
    return values, assigned, support


def weekly_factor_baseline(train, test, global_median):
    """Pooled weekly-cycle baseline (exploratory): the route median baseline times a city-wide hour-of-week factor.

    The base is the route median with at least 5 training trips, otherwise the global median (the route_median
    baseline). The factor of each of the 168 hour-of-week slots is the median, over all training trips in that slot,
    of duration divided by the trip's own route-median prediction; a slot with fewer than WEEKLY_FACTOR_MIN_TRIPS
    training trips uses factor 1. Training rows only."""
    levels = MEDIAN_BASELINES[WEEKLY_FACTOR_BASE]
    train_base, _, _ = hierarchical_median(train, train, levels, global_median)
    ratios = pd.DataFrame({'hour_of_week': train['hour_of_week'].to_numpy(),
                           'ratio': train[TARGET].to_numpy() / train_base})
    slots = ratios.groupby('hour_of_week')['ratio'].agg(['median', 'count']).reindex(range(HOURS_OF_WEEK))
    counts = slots['count'].fillna(0).astype(int).to_numpy()
    supported = counts >= WEEKLY_FACTOR_MIN_TRIPS
    factor = np.where(supported, slots['median'].to_numpy(), 1.0)
    base, base_levels, _ = hierarchical_median(train, test, levels, global_median)
    test_factor = factor[test['hour_of_week'].to_numpy()]
    info = {'base': WEEKLY_FACTOR_BASE, 'training_rows': int(len(train)), 'slots': HOURS_OF_WEEK,
            'min_training_trips_per_slot_for_a_factor': WEEKLY_FACTOR_MIN_TRIPS,
            'slots_with_a_factor': int(supported.sum()),
            'training_trips_per_slot': {'min': int(counts.min()), 'median': float(np.median(counts)),
                                        'max': int(counts.max())},
            'factor_min': float(factor.min()), 'factor_max': float(factor.max()),
            'factor_by_hour_of_week': [float(value) for value in factor],
            'base_levels_in_test': {str(k): int(v) for k, v in pd.Series(base_levels).value_counts().items()}}
    return base * test_factor, test_factor, base, info


def make_booster(features, leaves=31):
    return HistGradientBoostingRegressor(**{**BOOSTER, 'max_leaf_nodes': leaves},
                                         categorical_features=[f in ROUTE for f in features])


def fit_predict(model, train, test, features):
    start = time.perf_counter()
    with threadpool_limits(limits=NUMERIC_THREADS):
        model.fit(train[features], train[TARGET])
        prediction = np.maximum(model.predict(test[features]), 0)
    return prediction, time.perf_counter() - start


def fit_main_models(train, test):
    predictions, details, fitted = {}, {}, {}
    global_median = float(train[TARGET].median())
    predictions['global_median'] = np.full(len(test), global_median)
    details['global_median'] = {'training_median_minutes': global_median}
    for name, levels in MEDIAN_BASELINES.items():
        values, assigned, support = hierarchical_median(train, test, levels, global_median)
        predictions[name] = values
        details[name] = {'fallback_counts': {str(k): int(v) for k, v in pd.Series(assigned).value_counts().items()},
                         'levels': assigned, 'support': support}
    ridge = make_pipeline(OneHotEncoder(handle_unknown='ignore'), Ridge(alpha=RIDGE_ALPHA, solver='lsqr'))
    predictions['ridge'], seconds = fit_predict(ridge, train, test, FEATURES)
    details['ridge'] = {'fit_seconds': seconds}
    for leaves in (15, 31):
        name = f'boosting_leaves{leaves}'
        model = make_booster(FEATURES, leaves)
        predictions[name], seconds = fit_predict(model, train, test, FEATURES)
        details[name] = {'fit_seconds': seconds}
        fitted[name] = model
    return predictions, details, fitted


def reproduction_gate(taxi, samples, log):
    """Refit on the original January-April sample and compare with the stored May predictions.

    Covers the seven main models (development/ and contrasts_2026-10-25/), the four feature controls, including
    the no-month model of the secondary comparison, and the six October 25 learning-curve fits, whose training
    row IDs must also equal contrasts_2026-10-25/training_subsets.json."""
    train = add_time_groups(pd.concat([samples[m] for m in ANCHOR_TRAINING_MONTHS], ignore_index=True))
    valid = add_time_groups(samples[5])
    predictions, _, _ = fit_main_models(train, valid)
    for name, features in FEATURE_CONTROLS.items():
        predictions[name], _ = fit_predict(make_booster(features), train, valid, features)
    stored_ids = {row['model']: row['training_row_ids']
                  for row in json.loads((taxi / 'contrasts_2026-10-25/training_subsets.json').read_text())}
    subset_ids_equal = {}
    for (numerator, denominator, seed), ids in nested_subsets(train).items():
        name = f'size_{len(ids)}_seed{seed}'
        subset_ids_equal[name] = name in stored_ids and [int(i) for i in ids] == stored_ids[name]
        predictions[name], _ = fit_predict(make_booster(FEATURES), train.loc[ids], valid, FEATURES)
    development = pd.read_parquet(taxi / 'development/validation_predictions.parquet')
    contrasts = pd.read_parquet(taxi / 'contrasts_2026-10-25/validation_predictions.parquet')
    for stored in (development, contrasts):
        for field in [PICKUP, *FEATURES, TARGET]:
            if not np.array_equal(stored[field], valid[field]):
                raise Refusal(f'Stored development predictions are not aligned with the May sample ({field}).')
    differences = {}
    for name, value in predictions.items():
        stored = development if name in development.columns else contrasts
        if name not in stored.columns:
            raise Refusal(f'No stored development prediction for {name}.')
        differences[name] = float(np.max(np.abs(value - stored[name].to_numpy())))
    passed = (all(value <= REPRODUCTION_TOLERANCE for value in differences.values())
              and set(subset_ids_equal) == set(stored_ids) and all(subset_ids_equal.values()))
    log('GATE reproduction of stored development predictions:', 'passed' if passed else 'FAILED',
        json.dumps(differences), 'subset row IDs equal:', json.dumps(subset_ids_equal))
    if not passed:
        raise Refusal(f'Models do not reproduce the stored development predictions: {differences}, '
                      f'subset row IDs equal: {subset_ids_equal}')
    summary = {'training_rows': int(len(train)), 'validation_rows': int(len(valid)),
               'models_compared': len(differences),
               'max_abs_prediction_difference_minutes': differences, 'tolerance_minutes': REPRODUCTION_TOLERANCE,
               'learning_curve_subset_row_ids_equal_october_25': subset_ids_equal, 'passed': passed}
    return summary, predictions, valid


# ---------------------------------------------------------------------------
# Metrics and statistics
# ---------------------------------------------------------------------------
def score(actual, prediction, hours):
    error = np.abs(actual - prediction)
    peak = np.isin(hours, PEAK_HOURS)
    return {'n': int(len(actual)), 'mae_minutes': float(error.mean()),
            'p90_absolute_error_minutes': float(np.quantile(error, 0.9)),
            'peak_mae_minutes': float(error[peak].mean()), 'offpeak_mae_minutes': float(error[~peak].mean()),
            'mean_signed_error_minutes': float((prediction - actual).mean())}


def paired_t(difference):
    """Paired t-test and t-interval for the mean per-trip difference in absolute error."""
    n = int(difference.size)
    mean = float(difference.mean())
    sd = float(difference.std(ddof=1))
    if sd == 0.0:
        return {'n': n, 'mean_difference_minutes': mean, 'ci95_minutes': [mean, mean], 't_statistic': None,
                'df': n - 1, 'p_value_two_sided': 1.0 if mean == 0.0 else 0.0,
                'note': 'All paired differences are identical.'}
    se = sd / np.sqrt(n)
    t_statistic = mean / se
    half_width = float(scipy_stats.t.ppf(1 - ALPHA / 2, n - 1) * se)
    return {'n': n, 'mean_difference_minutes': mean, 'ci95_minutes': [mean - half_width, mean + half_width],
            't_statistic': float(t_statistic), 'df': n - 1,
            'p_value_two_sided': float(2 * scipy_stats.t.sf(abs(t_statistic), n - 1))}


def cluster_bootstrap(groups, model_error, comparator_error):
    """Paired cluster bootstrap with trip-weighted ratios (the development day bootstrap, generalized)."""
    keys, inverse = np.unique(groups, return_inverse=True)
    counts = np.bincount(inverse)
    difference_sums = np.bincount(inverse, weights=model_error - comparator_error)
    model_sums = np.bincount(inverse, weights=model_error)
    comparator_sums = np.bincount(inverse, weights=comparator_error)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.integers(0, len(keys), size=(BOOTSTRAP_DRAWS, len(keys)))
    difference = difference_sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    relative = 1 - model_sums[draws].sum(axis=1) / comparator_sums[draws].sum(axis=1)
    better = int((model_sums < comparator_sums).sum())
    worse = int((model_sums > comparator_sums).sum())
    return {'clusters': int(len(keys)), 'draws': BOOTSTRAP_DRAWS, 'seed': BOOTSTRAP_SEED,
            'difference_ci95_minutes': np.quantile(difference, [0.025, 0.975]).tolist(),
            'relative_reduction_ci95': np.quantile(relative, [0.025, 0.975]).tolist(),
            'clusters_model_better': better, 'clusters_model_worse': worse,
            'sign_test_p_value_two_sided': float(scipy_stats.binomtest(better, better + worse, 0.5).pvalue)
            if better + worse else None}


def trip_bootstrap(model_error, comparator_error):
    """Paired trip-level bootstrap of the MAE difference and the relative reduction."""
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    n = len(model_error)
    differences, relatives, done = [], [], 0
    while done < BOOTSTRAP_DRAWS:
        size = min(TRIP_BOOTSTRAP_CHUNK, BOOTSTRAP_DRAWS - done)
        index = rng.integers(0, n, size=(size, n))
        model_sum = model_error[index].sum(axis=1)
        comparator_sum = comparator_error[index].sum(axis=1)
        differences.append((model_sum - comparator_sum) / n)
        relatives.append(1 - model_sum / comparator_sum)
        done += size
    return {'draws': BOOTSTRAP_DRAWS, 'seed': BOOTSTRAP_SEED,
            'difference_ci95_minutes': np.quantile(np.concatenate(differences), [0.025, 0.975]).tolist(),
            'relative_reduction_ci95': np.quantile(np.concatenate(relatives), [0.025, 0.975]).tolist()}


def holm(p_values):
    order = sorted(p_values, key=p_values.get)
    adjusted, running = {}, 0.0
    for rank, key in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * p_values[key]))
        adjusted[key] = running
    return adjusted


def compare(name, comparator, errors, days, zones=None):
    model_error, comparator_error = errors[name], errors[comparator]
    result = {'model': name, 'comparator': comparator,
              'mae_model_minutes': float(model_error.mean()), 'mae_comparator_minutes': float(comparator_error.mean()),
              'relative_mae_reduction': float(1 - model_error.mean() / comparator_error.mean()),
              'paired_by_trip': paired_t(model_error - comparator_error),
              'day_cluster_bootstrap': cluster_bootstrap(days, model_error, comparator_error)}
    if zones is not None:
        result['pickup_zone_cluster_bootstrap'] = cluster_bootstrap(zones, model_error, comparator_error)
    return result


def month_reading(comparison):
    """Pre-specified statement for the secondary comparison (plan Section 6.3): primary model minus no-month model."""
    tt = comparison['paired_by_trip']
    day = comparison['day_cluster_bootstrap']['difference_ci95_minutes']
    significant = tt['p_value_two_sided'] < ALPHA
    if significant and tt['mean_difference_minutes'] < 0:
        direction = 'month_input_helped'
        statement = ('The month input helped on the test month: the primary model has a significantly lower MAE '
                     'than the same model without month (paired t-test by trip).')
    elif significant and tt['mean_difference_minutes'] > 0:
        direction = 'month_input_hurt'
        statement = ('The month input hurt on the test month: the same model without month has a significantly '
                     'lower MAE than the primary model (paired t-test by trip). The primary model is not replaced.')
    else:
        direction = 'no_significant_difference'
        statement = ('No significant difference between the primary model and the same model without month on the '
                     'test month (paired t-test by trip).')
    return {'significant_by_trip': bool(significant), 'direction': direction,
            'day_cluster_interval_excludes_zero': bool(day[1] < 0 or day[0] > 0), 'statement': statement}


def result_statement(criteria):
    """Pre-specified statement for the primary result (plan Section 7), chosen from C1-C3, R1 and R2."""
    c1 = criteria['C1_primary_model_mae_at_most_5_minutes']
    c2 = criteria['C2_relative_mae_reduction_at_least_10_percent']
    c3 = criteria['C3_significantly_better_paired_by_trip']
    unmet = [(code, text) for code, met, text in
             (('C1', c1, 'C1 (MAE at most 5.0 minutes)'),
              ('C2', c2, 'C2 (relative MAE reduction of at least 10% against the comparator)')) if not met]
    failed = [(code, text) for code, met, text in
              (('R1', criteria['R1_day_cluster_interval_below_zero'],
                'R1 (the day-cluster 95% interval lies entirely below zero)'),
               ('R2', criteria['R2_pickup_zone_cluster_interval_below_zero'],
                'R2 (the pickup-zone-cluster 95% interval lies entirely below zero)')) if not met]
    comparator = 'the strongest baseline selected on May in development (route + 3-hour block + weekend median)'
    if c3 and not unmet:
        outcome = 'targets_met_and_significant'
        statement = ("The proposal's targets were met on held-out June 2025 data, and the improvement over "
                     f'{comparator} is statistically significant.')
    elif c3:
        outcome = 'significant_but_target_not_met'
        statement = (f'The boosting model is significantly better than {comparator} on held-out June 2025 data, but '
                     'falls short of the proposed target: '
                     + ' and '.join(text for _, text in unmet) + (' is' if len(unmet) == 1 else ' are') + ' not met.')
    else:
        outcome = 'no_significant_improvement'
        statement = f'There is no significant improvement over {comparator} on June 2025.'
    if c3 and not failed:
        statement += ' Robust to day and zone clustering: R1 and R2 also hold.'
    elif c3:
        statement += (' Robustness ' + ('check' if len(failed) == 1 else 'checks') + ' not met: '
                      + ' and '.join(text for _, text in failed) + '.')
    return {'outcome': outcome, 'statement': statement, 'unmet_targets': [code for code, _ in unmet],
            'failed_robustness_checks': [code for code, _ in failed] if c3 else [],
            'rule': 'Plan Section 7, reporting language.'}


def table2_family(errors, days, models=MAIN_MODELS):
    """The method of the report draft's Table 2 for all pairs of the given models (robustness family, plan 6.4).

    Paired date bootstrap (the dates resampled with replacement, BOOTSTRAP_DRAWS draws, seed BOOTSTRAP_SEED,
    trip-weighted), its 95% interval and a two-sided bootstrap p-value 2(k + 1)/(B + 1) with k the smaller tail count,
    capped at 1; an exact two-sided sign test over dates on the daily MAE; Holm adjustment of each over all pairs. A
    pair is significant when its Holm-adjusted bootstrap p-value is below ALPHA (build_report_draft.py, November 16)."""
    keys, inverse = np.unique(days, return_inverse=True)
    counts = np.bincount(inverse)
    draws = np.random.default_rng(BOOTSTRAP_SEED).integers(0, len(keys), size=(BOOTSTRAP_DRAWS, len(keys)))
    daily = {name: np.bincount(inverse, weights=errors[name]) / counts for name in models}
    rows = []
    for i, first in enumerate(models):
        for second in models[i + 1:]:
            difference = errors[first] - errors[second]
            sums = np.bincount(inverse, weights=difference)
            boot = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
            tail = min(int((boot <= 0).sum()), int((boot >= 0).sum()))
            first_lower = int((daily[first] < daily[second]).sum())
            second_lower = int((daily[second] < daily[first]).sum())
            rows.append({'model_a': first, 'model_b': second,
                         'mean_difference_a_minus_b_minutes': float(difference.mean()),
                         'day_bootstrap_ci95_minutes': np.quantile(boot, [0.025, 0.975]).tolist(),
                         'bootstrap_p_value_two_sided': min(1.0, 2 * (tail + 1) / (BOOTSTRAP_DRAWS + 1)),
                         'dates': int(len(keys)), 'dates_a_lower': first_lower, 'dates_b_lower': second_lower,
                         'sign_test_p_value_two_sided': float(scipy_stats.binomtest(
                             first_lower, first_lower + second_lower, 0.5).pvalue) if first_lower + second_lower else 1.0})
    boot_holm = holm({(r['model_a'], r['model_b']): r['bootstrap_p_value_two_sided'] for r in rows})
    sign_holm = holm({(r['model_a'], r['model_b']): r['sign_test_p_value_two_sided'] for r in rows})
    for row in rows:
        pair = (row['model_a'], row['model_b'])
        row['bootstrap_p_holm'] = boot_holm[pair]
        row['sign_test_p_holm'] = sign_holm[pair]
        row['significant_bootstrap_holm'] = bool(boot_holm[pair] < ALPHA)
        row['significant_sign_test_holm'] = bool(sign_holm[pair] < ALPHA)
        row['significantly_better'] = ((row['model_a'] if row['mean_difference_a_minus_b_minutes'] < 0 else row['model_b'])
                                       if row['significant_bootstrap_holm'] else None)
    return {'method': 'Table 2 of the report draft: paired date bootstrap (10,000 draws, seed 4411025) with two-sided '
                      'bootstrap p-values 2(k+1)/(B+1), Holm-adjusted, and exact sign tests over dates, Holm-adjusted. '
                      'Robustness family; the pre-specified pairwise family is the trip-level t-test with Holm.',
            'pairs': rows}


def route_support_labels(train, test):
    support = train.groupby(ROUTE).size().rename('route_count')
    counts = test[ROUTE].join(support, on=ROUTE)['route_count'].fillna(0).astype(int).to_numpy()
    labels = np.select([counts >= 20, counts >= 5, counts >= 1], ['20+', '5-19', '1-4'], default='unseen')
    return counts, labels


def group_metrics(test, predictions, support_labels, run_mode, models):
    actual = test[TARGET].to_numpy()
    hours = test['hour'].to_numpy()
    dimensions = {'hour': hours, 'weekday': test['weekday'].to_numpy(),
                  'period': np.where(np.isin(hours, PEAK_HOURS), 'peak', 'off-peak'),
                  'route_support': support_labels}
    rows = []
    for dimension, labels in dimensions.items():
        for label in np.unique(labels):
            mask = labels == label
            for name in models:
                rows.append({'run_mode': run_mode, 'dimension': dimension, 'group': str(label), 'n': int(mask.sum()),
                             'model': name, 'mae_minutes': float(np.abs(actual[mask] - predictions[name][mask]).mean())})
    return pd.DataFrame(rows)


def learning_curve_summary(subsets, primary_info, metrics):
    rows = []
    for numerator, denominator in LEARNING_CURVE_FRACTIONS:
        fits = []
        for seed in LEARNING_CURVE_SEEDS:
            model = metrics[lc_name(PRIMARY_MODEL, numerator, denominator, seed)]['mae_minutes']
            comparator = metrics[lc_name(PRIMARY_COMPARATOR, numerator, denominator, seed)]['mae_minutes']
            fits.append({'seed': seed, 'training_rows': int(len(subsets[(numerator, denominator, seed)])),
                         'primary_model_mae_minutes': model, 'comparator_mae_minutes': comparator,
                         'difference_minutes': model - comparator})
        model_values = [f['primary_model_mae_minutes'] for f in fits]
        comparator_values = [f['comparator_mae_minutes'] for f in fits]
        rows.append({'fraction': f'{numerator}/{denominator}', 'training_rows': fits[0]['training_rows'],
                     'runs': len(fits),
                     'primary_model_mae_mean': float(np.mean(model_values)),
                     'primary_model_mae_min': float(min(model_values)), 'primary_model_mae_max': float(max(model_values)),
                     'comparator_mae_mean': float(np.mean(comparator_values)),
                     'comparator_mae_min': float(min(comparator_values)), 'comparator_mae_max': float(max(comparator_values)),
                     'mean_difference_minutes': float(np.mean([f['difference_minutes'] for f in fits])),
                     'fits': fits})
    model = metrics[PRIMARY_MODEL]['mae_minutes']
    comparator = metrics[PRIMARY_COMPARATOR]['mae_minutes']
    rows.append({'fraction': '1/1', 'training_rows': primary_info['rows'], 'runs': 1,
                 'primary_model_mae_mean': model, 'primary_model_mae_min': model, 'primary_model_mae_max': model,
                 'comparator_mae_mean': comparator, 'comparator_mae_min': comparator, 'comparator_mae_max': comparator,
                 'mean_difference_minutes': model - comparator,
                 'fits': [{'seed': None, 'training_rows': primary_info['rows'], 'primary_model_mae_minutes': model,
                           'comparator_mae_minutes': comparator, 'difference_minutes': model - comparator,
                           'note': 'The full primary training set is the primary fit itself.'}]})
    return {'procedure': 'Nested random subsets of the primary training rows, drawn separately within each pickup '
                         'month (October 25 procedure); seeds 441, 442, 443; the primary model configuration and the '
                         'primary comparator are fitted on the same subset. Descriptive: no tests.',
            'rows': rows}


# ---------------------------------------------------------------------------
# Evaluation shared by the dry run and the final run
# ---------------------------------------------------------------------------
def evaluate(samples, test, test_month, run_mode, log):
    primary_train, primary_info = build_training_set(samples, range(1, test_month), test_month)
    anchor_train, anchor_info = build_training_set(samples, ANCHOR_TRAINING_MONTHS, test_month)
    cutoff = pd.Timestamp(year=YEAR, month=test_month, day=1)
    test = add_time_groups(test)
    overlap = pd.MultiIndex.from_frame(primary_train[TRIP_KEY]).intersection(pd.MultiIndex.from_frame(test[TRIP_KEY]))
    leakage = {'primary_training_dropoffs_before_cutoff': bool(primary_train[DROPOFF].lt(cutoff).all()),
               'anchor_training_dropoffs_before_cutoff': bool(anchor_train[DROPOFF].lt(cutoff).all()),
               'test_pickups_on_or_after_cutoff': bool(test[PICKUP].ge(cutoff).all()),
               'overlapping_trip_keys_with_training': int(len(overlap))}
    if not (all(v for k, v in leakage.items() if k != 'overlapping_trip_keys_with_training') and len(overlap) == 0):
        raise Refusal(f'Leakage checks failed: {leakage}')
    log('TRAINING primary', json.dumps(primary_info))
    log('TRAINING anchor', json.dumps(anchor_info))

    actual = test[TARGET].to_numpy()
    hours = test['hour'].to_numpy()
    predictions, details, fitted = fit_main_models(primary_train, test)
    global_median = details['global_median']['training_median_minutes']
    # Exploratory cyclical baseline: route x hour-of-week median, then the primary comparator's back-off chain.
    values, levels, support = hierarchical_median(primary_train, test, CYCLICAL_LEVELS, global_median)
    predictions[CYCLICAL_BASELINE] = values
    details[CYCLICAL_BASELINE] = {'fallback_counts': {str(k): int(v) for k, v in pd.Series(levels).value_counts().items()},
                                  'levels': levels, 'support': support}
    # Exploratory pooled weekly-cycle baseline: route median x city-wide hour-of-week factor (training rows only).
    weekly_values, weekly_factor, weekly_base, weekly_info = weekly_factor_baseline(primary_train, test, global_median)
    predictions[WEEKLY_FACTOR_BASELINE] = weekly_values
    # Feature controls; no_month is also the model of the pre-specified secondary comparison.
    for name, features in FEATURE_CONTROLS.items():
        predictions[name], seconds = fit_predict(make_booster(features), primary_train, test, features)
        details[name] = {'features': features, 'fit_seconds': seconds}
    anchor_values, anchor_levels, _ = hierarchical_median(anchor_train, test, MEDIAN_BASELINES[PRIMARY_COMPARATOR],
                                                          float(anchor_train[TARGET].median()))
    predictions['anchor_route_block_weekend_median'] = anchor_values
    predictions['anchor_boosting_leaves31'], seconds = fit_predict(make_booster(FEATURES), anchor_train, test, FEATURES)
    details['anchor_boosting_leaves31'] = {'fit_seconds': seconds}
    # Exploratory: the month question F1 in the reviewer's setting (January-April training, month as an input).
    no_month_features = FEATURE_CONTROLS[SECONDARY_MONTH_MODEL]
    predictions[ANCHOR_NO_MONTH], seconds = fit_predict(make_booster(no_month_features), anchor_train, test,
                                                        no_month_features)
    details[ANCHOR_NO_MONTH] = {'features': no_month_features, 'fit_seconds': seconds}
    anchor_fallbacks = {str(k): int(v) for k, v in pd.Series(anchor_levels).value_counts().items()}
    # Exploratory learning curve on nested subsets of the primary training rows.
    subsets = nested_subsets(primary_train)
    for (numerator, denominator, seed), ids in subsets.items():
        subset = primary_train.loc[ids]
        booster_name = lc_name(PRIMARY_MODEL, numerator, denominator, seed)
        predictions[booster_name], seconds = fit_predict(make_booster(FEATURES), subset, test, FEATURES)
        details[booster_name] = {'fit_seconds': seconds, 'training_rows': int(len(ids))}
        comparator_name = lc_name(PRIMARY_COMPARATOR, numerator, denominator, seed)
        predictions[comparator_name], _, _ = hierarchical_median(subset, test, MEDIAN_BASELINES[PRIMARY_COMPARATOR],
                                                                 float(subset[TARGET].median()))
    log('FITTED', ', '.join(f'{k}={v["fit_seconds"]:.2f}s' for k, v in details.items() if 'fit_seconds' in v))

    # Diagnostic: how the month feature is used for a month that the training data never contain.
    latest_month = int(primary_train['month'].max())
    altered = test[FEATURES].copy()
    altered['month'] = latest_month
    with threadpool_limits(limits=NUMERIC_THREADS):
        as_latest = np.maximum(fitted[PRIMARY_MODEL].predict(altered), 0)
    month_diagnostic = {'test_month_value': test_month, 'latest_training_month_value': latest_month,
                        'max_abs_change_when_month_set_to_latest_training_month':
                            float(np.max(np.abs(as_latest - predictions[PRIMARY_MODEL])))}

    errors = {name: np.abs(actual - value) for name, value in predictions.items()}
    metrics = {name: score(actual, value, hours) for name, value in predictions.items()}
    days = test[PICKUP].dt.strftime('%Y-%m-%d').to_numpy()
    zones = test['PULocationID'].to_numpy()

    primary = compare(PRIMARY_MODEL, PRIMARY_COMPARATOR, errors, days, zones)
    primary['trip_bootstrap'] = trip_bootstrap(errors[PRIMARY_MODEL], errors[PRIMARY_COMPARATOR])
    paired = primary['paired_by_trip']
    criteria = {
        'C1_primary_model_mae_at_most_5_minutes': metrics[PRIMARY_MODEL]['mae_minutes'] <= TARGET_MAE_MAX_MINUTES,
        'C2_relative_mae_reduction_at_least_10_percent': primary['relative_mae_reduction'] >= TARGET_RELATIVE_REDUCTION,
        'C3_significantly_better_paired_by_trip': paired['p_value_two_sided'] < ALPHA and paired['ci95_minutes'][1] < 0,
        'R1_day_cluster_interval_below_zero': primary['day_cluster_bootstrap']['difference_ci95_minutes'][1] < 0,
        'R2_pickup_zone_cluster_interval_below_zero': primary['pickup_zone_cluster_bootstrap']['difference_ci95_minutes'][1] < 0,
        'C2_supplementary_trip_bootstrap_lower_bound_at_least_10_percent':
            primary['trip_bootstrap']['relative_reduction_ci95'][0] >= TARGET_RELATIVE_REDUCTION,
    }
    criteria = {k: bool(v) for k, v in criteria.items()}
    statement = result_statement(criteria)

    # Pre-specified secondary comparison (plan Section 6.3): does the month input help or hurt on the test month?
    secondary = compare(PRIMARY_MODEL, SECONDARY_MONTH_MODEL, errors, days)
    secondary['reading'] = month_reading(secondary)
    secondary['note'] = ('Both models are fitted on the primary training set. Reported whatever it shows; the primary '
                         'model is not replaced. Not part of the Holm family of Section 6.4.')

    versus_primary = {name: compare(PRIMARY_MODEL, name, errors, days) for name in MAIN_MODELS if name != PRIMARY_MODEL}
    pair_tests = {}
    for i, first in enumerate(MAIN_MODELS):
        for second in MAIN_MODELS[i + 1:]:
            pair_tests[(first, second)] = paired_t(errors[first] - errors[second])
    adjusted = holm({pair: result['p_value_two_sided'] for pair, result in pair_tests.items()})
    pairwise = []
    for (first, second), result in pair_tests.items():
        better = None
        if adjusted[(first, second)] < ALPHA:
            better = first if result['mean_difference_minutes'] < 0 else second
        pairwise.append({'model_a': first, 'model_b': second,
                         'mean_difference_a_minus_b_minutes': result['mean_difference_minutes'],
                         'ci95_minutes': result['ci95_minutes'], 'p_value_two_sided': result['p_value_two_sided'],
                         'holm_adjusted_p_value': adjusted[(first, second)], 'significantly_better': better})
    # Robustness family with the method of the report draft's Table 2 (plan Section 6.4).
    table2 = table2_family(errors, days)
    trip_verdicts = {(row['model_a'], row['model_b']): row['significantly_better'] for row in pairwise}
    table2['pairs_where_verdict_differs_from_trip_level_family'] = [
        [row['model_a'], row['model_b']] for row in table2['pairs']
        if row['significantly_better'] != trip_verdicts[(row['model_a'], row['model_b'])]]

    exploratory = {
        'feature_controls': {name: compare(PRIMARY_MODEL, name, errors, days)
                             for name in FEATURE_CONTROLS if name != SECONDARY_MONTH_MODEL},
        'anchor_january_april_training': {
            'training_set': anchor_info,
            'booster_vs_baseline': compare('anchor_boosting_leaves31', 'anchor_route_block_weekend_median', errors, days),
            'primary_booster_vs_anchor_booster': compare(PRIMARY_MODEL, 'anchor_boosting_leaves31', errors, days),
            'baseline_fallback_counts': anchor_fallbacks,
        },
        'month_input_january_april_training': {
            'question': 'F1 in the reviewer\'s setting: January-April training with month as an input, tested on a month '
                        'that never occurs in training. Exploratory: intervals only, no statement rule.',
            'anchor_booster_vs_anchor_no_month': compare('anchor_boosting_leaves31', ANCHOR_NO_MONTH, errors, days),
        },
        'month_feature_diagnostic': month_diagnostic,
        'cyclical_baseline': {
            'definition': 'Route x hour-of-week (weekday x 24 + hour) median with at least 10 training trips; '
                          'otherwise route x 3-hour block x weekend (10), route x block (10), route (5), global median.',
            'fallback_counts': details[CYCLICAL_BASELINE]['fallback_counts'],
            'primary_model_vs_cyclical': compare(PRIMARY_MODEL, CYCLICAL_BASELINE, errors, days),
            'cyclical_vs_primary_comparator': compare(CYCLICAL_BASELINE, PRIMARY_COMPARATOR, errors, days),
        },
        'pooled_weekly_cycle_baseline': {
            'definition': 'Route median with at least 5 training trips, otherwise the global median, times a city-wide '
                          'factor for the hour of the week (168 slots): the median over all training trips in the '
                          'slot of duration divided by the trip\'s route-median prediction; factor 1 for a slot with '
                          'fewer than 10 training trips.',
            'factor_estimation': weekly_info,
            'primary_model_vs_pooled_weekly': compare(PRIMARY_MODEL, WEEKLY_FACTOR_BASELINE, errors, days),
            'pooled_weekly_vs_primary_comparator': compare(WEEKLY_FACTOR_BASELINE, PRIMARY_COMPARATOR, errors, days),
            'pooled_weekly_vs_route_median': compare(WEEKLY_FACTOR_BASELINE, WEEKLY_FACTOR_BASE, errors, days),
        },
        'learning_curve': learning_curve_summary(subsets, primary_info, metrics),
    }

    # Code checks that do not depend on the results (the dry run requires them to pass).
    cyclical_levels = details[CYCLICAL_BASELINE]['levels']
    outside = cyclical_levels != 'route_hour_of_week'
    sanity = {
        'cyclical_equals_comparator_outside_hour_of_week_cells':
            bool(np.array_equal(predictions[CYCLICAL_BASELINE][outside], predictions[PRIMARY_COMPARATOR][outside])
                 and np.array_equal(cyclical_levels[outside], details[PRIMARY_COMPARATOR]['levels'][outside])),
        'learning_curve_subsets_nested_within_primary_rows': subsets_nested(subsets, set(primary_train.index)),
        'pooled_weekly_equals_route_median_times_factor':
            bool(np.array_equal(weekly_base, predictions[WEEKLY_FACTOR_BASE])
                 and np.array_equal(predictions[WEEKLY_FACTOR_BASELINE], predictions[WEEKLY_FACTOR_BASE] * weekly_factor)
                 and len(weekly_info['factor_by_hour_of_week']) == HOURS_OF_WEEK),
    }

    route_counts, support_labels = route_support_labels(primary_train, test)
    groups = group_metrics(test, predictions, support_labels, run_mode,
                           [*MAIN_MODELS, SECONDARY_MONTH_MODEL, CYCLICAL_BASELINE, WEEKLY_FACTOR_BASELINE])
    table = test[[PICKUP, DROPOFF, *FEATURES, TARGET]].copy()
    table.insert(0, 'run_mode', run_mode)
    for name, value in predictions.items():
        table[name] = value
    table['baseline_level'] = details[PRIMARY_COMPARATOR]['levels']
    table['baseline_training_support'] = details[PRIMARY_COMPARATOR]['support']
    table['cyclical_level'] = details[CYCLICAL_BASELINE]['levels']
    table['cyclical_training_support'] = details[CYCLICAL_BASELINE]['support']
    table['weekly_factor'] = weekly_factor
    table['training_route_count'] = route_counts

    results = {
        'training_sets': {'primary_expanding_window': primary_info, 'anchor_january_april': anchor_info},
        'leakage_checks': leakage,
        'test_sample': {'rows': int(len(test)), 'pickup_dates': int(len(np.unique(days))),
                        'pickup_zones': int(len(np.unique(zones))),
                        'duplicate_trip_keys': int(test.duplicated(subset=TRIP_KEY).sum()),
                        'routes_unseen_in_primary_training': int((route_counts == 0).sum())},
        'metrics': metrics,
        'baseline_fallback_counts': {name: details[name]['fallback_counts'] for name in MEDIAN_BASELINES},
        'fit_seconds': {k: v['fit_seconds'] for k, v in details.items() if 'fit_seconds' in v},
        'primary_comparison': primary,
        'criteria': criteria,
        'result_statement': statement,
        'secondary_month_comparison': secondary,
        'comparisons_with_primary_model': versus_primary,
        'pairwise_paired_t_tests_holm': pairwise,
        'pairwise_table2_method_robustness': table2,
        'exploratory': exploratory,
        'sanity_checks': sanity,
    }
    return results, table, groups, predictions


# ---------------------------------------------------------------------------
# Human-readable summary
# ---------------------------------------------------------------------------
def minutes(value):
    return f'{value:.3f}'.replace('-', '−')


def interval(values):
    return f'[{minutes(values[0])}, {minutes(values[1])}]'


def p_text(value):
    if value is None:
        return 'n/a'
    if value < 1e-16:
        return '< 1e-16'
    return f'{value:.1e}' if value < 0.001 else f'{value:.3f}'


def percent(value):
    return f'{100 * value:.1f}%'.replace('-', '−')


def write_summary(path, run_mode, label, record, results, extra_lines):
    m = results['metrics']
    p = results['primary_comparison']
    c = results['criteria']
    lines = []
    if run_mode == 'DRY RUN':
        lines += ['# DRY RUN - CS441 taxi final evaluation pipeline', '',
                  f'> **{label}**', '']
    else:
        lines += ['# CS441 taxi travel time | Final held-out evaluation, June 2025', '', f'> {label}', '']
    lines += [f'Created {results["created_utc"]} (UTC). Plan SHA-256 at run time: `{record["plan"].get("sha256")}`. '
              f'Script SHA-256: `{record["script_sha256"]}`.', '']
    lines += ['## Gates', '', '| Check | Result |', '|---|---|']
    for name, value in record['gates'].items():
        lines.append(f'| {name} | {value} |')
    lines += ['', '## Training sets', '']
    names = {'primary_expanding_window': 'Primary (expanding window)', 'anchor_january_april': 'Anchor (January-April)'}
    for key, info in results['training_sets'].items():
        lines.append(f'- {names.get(key, key)}: pickup months {", ".join(info["pickup_months"])}; '
                     f'{info["candidate_rows"]:,} candidate rows, {info["purged_at_cutoff"]:,} removed because the drop-off '
                     f'was at or after {info["label_cutoff"]}, {info["rows"]:,} used.')
    curve = results['exploratory']['learning_curve']['rows']
    lines.append('- Learning-curve subsets of the primary rows: '
                 + ', '.join(f'{row["fraction"]} = {row["training_rows"]:,} rows' for row in curve) + '.')
    if run_mode == 'DRY RUN':
        found = record['final_training_sets']['found_counts']
        lines += ['', 'With May standing in for June, the months before the test month are January-April, so the primary '
                      'and anchor training sets coincide here. In the final run they differ (January-May versus January-April).',
                  '', f'The final (June) training sets, computed here from the development samples only, equal the sizes '
                      f'written into the plan: primary {found["primary_rows"]:,} rows ({found["primary_purged_at_cutoff"]} '
                      f'removed by the cutoff), anchor {found["anchor_rows"]:,} rows, learning-curve subsets '
                  + ', '.join(f'{k} = {v:,} rows' for k, v in found['learning_curve_rows'].items()) + '.']
    t = results['test_sample']
    lines += ['', f'Test sample: {t["rows"]:,} trips on {t["pickup_dates"]} pickup dates from {t["pickup_zones"]} pickup zones; '
              f'{t["routes_unseen_in_primary_training"]} trips on routes unseen in training; '
              f'{t["duplicate_trip_keys"]} duplicated trip keys.', '']
    lines += ['## Main comparison (all models scored on the same trips)', '',
              '| Model | MAE (min) | 90th pct. abs. error | Peak MAE | Off-peak MAE | Mean signed error | '
              'Boosting-31 minus model, 95% CI by trip | 95% CI by day |',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for name in MAIN_MODELS:
        row = m[name]
        if name == PRIMARY_MODEL:
            diff_trip = diff_day = 'reference'
        else:
            comparison = results['comparisons_with_primary_model'][name]
            diff_trip = (f'{minutes(comparison["paired_by_trip"]["mean_difference_minutes"])} '
                         f'{interval(comparison["paired_by_trip"]["ci95_minutes"])}')
            diff_day = interval(comparison['day_cluster_bootstrap']['difference_ci95_minutes'])
        lines.append(f'| {DISPLAY[name]} | {minutes(row["mae_minutes"])} | {minutes(row["p90_absolute_error_minutes"])} | '
                     f'{minutes(row["peak_mae_minutes"])} | {minutes(row["offpeak_mae_minutes"])} | '
                     f'{minutes(row["mean_signed_error_minutes"])} | {diff_trip} | {diff_day} |')
    paired = p['paired_by_trip']
    lines += ['', 'Peak hours are 07:00-09:59 and 16:00-19:59 on all days. A negative difference favors the boosting model. '
                  'Mean signed error is prediction minus actual; a negative value means trips took longer than predicted on average.', '',
              '## Primary comparison: boosting (31 leaves) versus route + 3-hour block + weekend median', '',
              f'- MAE {minutes(p["mae_model_minutes"])} versus {minutes(p["mae_comparator_minutes"])} minutes; '
              f'relative reduction {percent(p["relative_mae_reduction"])}.',
              f'- Paired by trip (primary test): mean difference {minutes(paired["mean_difference_minutes"])} minutes, '
              f'95% t-interval {interval(paired["ci95_minutes"])}, two-sided p {p_text(paired["p_value_two_sided"])} '
              f'(n = {paired["n"]:,}).',
              f'- Trip bootstrap ({p["trip_bootstrap"]["draws"]:,} draws): difference {interval(p["trip_bootstrap"]["difference_ci95_minutes"])}; '
              f'relative reduction [{percent(p["trip_bootstrap"]["relative_reduction_ci95"][0])}, '
              f'{percent(p["trip_bootstrap"]["relative_reduction_ci95"][1])}].']
    for key, title in [('day_cluster_bootstrap', 'pickup dates (R1)'), ('pickup_zone_cluster_bootstrap', 'pickup zones (R2)')]:
        b = p[key]
        lines.append(f'- Clustered by {title}, {b["clusters"]} clusters: difference {interval(b["difference_ci95_minutes"])}; '
                     f'relative reduction [{percent(b["relative_reduction_ci95"][0])}, {percent(b["relative_reduction_ci95"][1])}]; '
                     f'boosting has the lower error in {b["clusters_model_better"]} of {b["clusters"]} clusters and the higher '
                     f'error in {b["clusters_model_worse"]} (two-sided sign test p {p_text(b["sign_test_p_value_two_sided"])}).')
    lines += ['', '## Pre-specified criteria', '', '| Criterion | Met |', '|---|---|']
    for name, value in c.items():
        lines.append(f'| {name} | {"yes" if value else "no"} |')
    rs = results['result_statement']
    pooled = results['exploratory']['pooled_weekly_cycle_baseline']['primary_model_vs_pooled_weekly']
    lines += ['', f'Pre-specified result statement (plan Section 7, chosen by the script): **{rs["statement"]}**', '',
              f'Exploratory reading beside C2 (plan Section 7): against the pooled weekly-cycle baseline, which was added '
              f'on November 21 and is not part of the criteria, the primary model\'s relative MAE reduction is '
              f'{percent(pooled["relative_mae_reduction"])} (MAE {minutes(pooled["mae_model_minutes"])} versus '
              f'{minutes(pooled["mae_comparator_minutes"])} minutes; difference '
              f'{minutes(pooled["paired_by_trip"]["mean_difference_minutes"])}, 95% t-interval '
              f'{interval(pooled["paired_by_trip"]["ci95_minutes"])}, day-cluster interval '
              f'{interval(pooled["day_cluster_bootstrap"]["difference_ci95_minutes"])}).']
    s = results['secondary_month_comparison']
    st = s['paired_by_trip']
    lines += ['', '## Pre-specified secondary comparison: the month input (plan Section 6.3)', '',
              f'- {DISPLAY[PRIMARY_MODEL]} (with month) versus {DISPLAY[SECONDARY_MONTH_MODEL]}, both fitted on the primary '
              f'training set: MAE {minutes(s["mae_model_minutes"])} versus {minutes(s["mae_comparator_minutes"])} minutes.',
              f'- Paired by trip: mean difference (with month minus without) {minutes(st["mean_difference_minutes"])} minutes, '
              f'95% t-interval {interval(st["ci95_minutes"])}, two-sided p {p_text(st["p_value_two_sided"])}.',
              f'- Clustered by pickup dates: {interval(s["day_cluster_bootstrap"]["difference_ci95_minutes"])} '
              f'({"excludes" if s["reading"]["day_cluster_interval_excludes_zero"] else "includes"} zero).',
              f'- Pre-specified statement: {s["reading"]["statement"]}']
    lines += ['', '## Pairwise paired t-tests among the seven main models (Holm-adjusted)', '',
              '| Model A | Model B | Mean A minus B (min) | 95% CI | Holm p | Significantly better |',
              '|---|---|---:|---:|---:|---|']
    for row in results['pairwise_paired_t_tests_holm']:
        lines.append(f'| {DISPLAY[row["model_a"]]} | {DISPLAY[row["model_b"]]} | '
                     f'{minutes(row["mean_difference_a_minus_b_minutes"])} | {interval(row["ci95_minutes"])} | '
                     f'{p_text(row["holm_adjusted_p_value"])} | '
                     f'{DISPLAY[row["significantly_better"]] if row["significantly_better"] else "neither"} |')
    t2 = results['pairwise_table2_method_robustness']
    lines += ['', '## Robustness family: the 21 pairs with the method of the report\'s Table 2 (plan Section 6.4)', '',
              'Paired date bootstrap (10,000 draws, seed 4411025) with two-sided bootstrap p-values, Holm-adjusted, and '
              'exact sign tests over dates, Holm-adjusted. "Significantly better" uses the Holm-adjusted bootstrap '
              'p-value; the trip-level family above remains the pre-specified one.', '',
              '| Model A | Model B | Mean A minus B (min) | 95% CI by day | Holm bootstrap p | Dates A lower / B lower | '
              'Holm sign-test p | Significantly better |',
              '|---|---|---:|---:|---:|---:|---:|---|']
    for row in t2['pairs']:
        lines.append(f'| {DISPLAY[row["model_a"]]} | {DISPLAY[row["model_b"]]} | '
                     f'{minutes(row["mean_difference_a_minus_b_minutes"])} | {interval(row["day_bootstrap_ci95_minutes"])} | '
                     f'{p_text(row["bootstrap_p_holm"])} | {row["dates_a_lower"]} / {row["dates_b_lower"]} of {row["dates"]} | '
                     f'{p_text(row["sign_test_p_holm"])} | '
                     f'{DISPLAY[row["significantly_better"]] if row["significantly_better"] else "neither"} |')
    differing = t2['pairs_where_verdict_differs_from_trip_level_family']
    lines += ['', 'Pairs whose verdict differs from the trip-level family: '
              + ('; '.join(f'{DISPLAY[a]} versus {DISPLAY[b]}' for a, b in differing) if differing else 'none') + '.']
    lines += ['', '## Additional models (secondary and exploratory)', '',
              '| Model | MAE (min) | 90th pct. abs. error | Peak MAE | Off-peak MAE | Mean signed error |',
              '|---|---:|---:|---:|---:|---:|']
    for name in (SECONDARY_MONTH_MODEL, CYCLICAL_BASELINE, WEEKLY_FACTOR_BASELINE, 'anchor_boosting_leaves31',
                 'anchor_route_block_weekend_median', ANCHOR_NO_MONTH):
        row = m[name]
        lines.append(f'| {DISPLAY[name]} | {minutes(row["mae_minutes"])} | {minutes(row["p90_absolute_error_minutes"])} | '
                     f'{minutes(row["peak_mae_minutes"])} | {minutes(row["offpeak_mae_minutes"])} | '
                     f'{minutes(row["mean_signed_error_minutes"])} |')
    e = results['exploratory']
    lines += ['', '## Exploratory analyses (reported, never used for selection)', '',
              '| Comparison | Model MAE | Comparator MAE | Mean difference, 95% CI by trip | 95% CI by day |',
              '|---|---:|---:|---:|---:|']
    exploratory_rows = [(f'Full boosting minus {DISPLAY[k]}', v) for k, v in e['feature_controls'].items()]
    anchor = e['anchor_january_april_training']
    cyclical = e['cyclical_baseline']
    weekly = e['pooled_weekly_cycle_baseline']
    exploratory_rows += [('January-April boosting minus January-April baseline', anchor['booster_vs_baseline']),
                         ('Primary boosting minus January-April boosting', anchor['primary_booster_vs_anchor_booster']),
                         ('January-April boosting (with month) minus January-April boosting without month (F1, '
                          'reviewer\'s setting)', e['month_input_january_april_training']['anchor_booster_vs_anchor_no_month']),
                         (f'Full boosting minus {DISPLAY[CYCLICAL_BASELINE]}', cyclical['primary_model_vs_cyclical']),
                         (f'{DISPLAY[CYCLICAL_BASELINE]} minus {DISPLAY[PRIMARY_COMPARATOR]}',
                          cyclical['cyclical_vs_primary_comparator']),
                         (f'Full boosting minus {DISPLAY[WEEKLY_FACTOR_BASELINE]}', weekly['primary_model_vs_pooled_weekly']),
                         (f'{DISPLAY[WEEKLY_FACTOR_BASELINE]} minus {DISPLAY[PRIMARY_COMPARATOR]}',
                          weekly['pooled_weekly_vs_primary_comparator']),
                         (f'{DISPLAY[WEEKLY_FACTOR_BASELINE]} minus {DISPLAY[WEEKLY_FACTOR_BASE]}',
                          weekly['pooled_weekly_vs_route_median'])]
    for title, comparison in exploratory_rows:
        tt = comparison['paired_by_trip']
        lines.append(f'| {title} | {minutes(comparison["mae_model_minutes"])} | {minutes(comparison["mae_comparator_minutes"])} | '
                     f'{minutes(tt["mean_difference_minutes"])} {interval(tt["ci95_minutes"])} | '
                     f'{interval(comparison["day_cluster_bootstrap"]["difference_ci95_minutes"])} |')
    counts = cyclical['fallback_counts']
    wf = weekly['factor_estimation']
    lines += ['', 'Cyclical baseline levels used: ' + ', '.join(f'{k} {v:,}' for k, v in counts.items()) + '.', '',
              f'Pooled weekly factor: estimated from {wf["training_rows"]:,} training trips; {wf["slots_with_a_factor"]} of '
              f'{wf["slots"]} hour-of-week slots have at least {wf["min_training_trips_per_slot_for_a_factor"]} training '
              f'trips (fewest {wf["training_trips_per_slot"]["min"]:,}, median {wf["training_trips_per_slot"]["median"]:,.1f}, '
              f'most {wf["training_trips_per_slot"]["max"]:,}); factors range from {wf["factor_min"]:.3f} to '
              f'{wf["factor_max"]:.3f}. Base level in the test sample: '
              + ', '.join(f'{k} {v:,}' for k, v in wf['base_levels_in_test'].items()) + '.', '',
              '### Learning curve (primary model configuration and primary comparator on nested subsets)', '',
              '| Share of primary rows | Training rows | Boosting MAE, mean [min, max] | Comparator MAE, mean [min, max] | '
              'Mean difference (min) |',
              '|---|---:|---:|---:|---:|']
    for row in curve:
        lines.append(f'| {row["fraction"]} | {row["training_rows"]:,} | {minutes(row["primary_model_mae_mean"])} '
                     f'[{minutes(row["primary_model_mae_min"])}, {minutes(row["primary_model_mae_max"])}] | '
                     f'{minutes(row["comparator_mae_mean"])} [{minutes(row["comparator_mae_min"])}, '
                     f'{minutes(row["comparator_mae_max"])}] | {minutes(row["mean_difference_minutes"])} |')
    lines += ['', 'Ranges are over the three subsample seeds (441, 442, 443), not confidence intervals; the 1/1 row is the '
                  'primary fit itself.']
    md = e['month_feature_diagnostic']
    change = md['max_abs_change_when_month_set_to_latest_training_month']
    effect = ('leaves every primary prediction unchanged' if change == 0
              else f'changes the primary predictions by at most {change:.3g} minutes')
    lines += ['', f'Month diagnostic: replacing the test month value {md["test_month_value"]} by the latest training month '
              f'{md["latest_training_month_value"]} {effect}.', '',
              'Code checks: ' + ', '.join(f'{k} {"passed" if v else "FAILED"}' for k, v in results['sanity_checks'].items())
              + '.', '']
    lines += extra_lines
    path.write_text('\n'.join(lines) + '\n')


# ---------------------------------------------------------------------------
# Dry-run cross-checks against the stored November 9 rolling validation
# ---------------------------------------------------------------------------
def table2_reproduction_check(gate_predictions, gate_valid):
    """Dry run only: on the stored development predictions (reproduced by the gate), table2_family() must give the
    report draft's Table 2 pairwise results (generated/pairwise_tests_may.csv) to the precision of that file."""
    path = PROJECT_ROOT / TABLE2_MAY_PAIRWISE['path']
    if not path.is_file():
        return {'file': TABLE2_MAY_PAIRWISE['path'], 'present': False, 'passed': False}
    file_hash = sha256(path)
    actual = gate_valid[TARGET].to_numpy()
    errors = {name: np.abs(actual - gate_predictions[name]) for name in MAIN_MODELS}
    family = table2_family(errors, gate_valid[PICKUP].dt.strftime('%Y-%m-%d').to_numpy())
    stored = pd.read_csv(path)
    close = lambda a, b: bool(np.isclose(a, b, rtol=1e-8, atol=1e-12))
    mismatches = []
    for row, (_, ref) in zip(family['pairs'], stored.iterrows()):
        same = (row['model_a'] == ref['column_a'] and row['model_b'] == ref['column_b']
                and close(row['mean_difference_a_minus_b_minutes'], ref['mae_a_minus_b'])
                and close(row['day_bootstrap_ci95_minutes'][0], ref['ci95_low'])
                and close(row['day_bootstrap_ci95_minutes'][1], ref['ci95_high'])
                and close(row['bootstrap_p_value_two_sided'], ref['bootstrap_p'])
                and close(row['bootstrap_p_holm'], ref['bootstrap_p_holm'])
                and close(row['sign_test_p_value_two_sided'], ref['sign_test_p'])
                and close(row['sign_test_p_holm'], ref['sign_test_p_holm'])
                and row['dates'] == int(ref['dates']) and row['dates_a_lower'] == int(ref['dates_a_lower'])
                and row['dates_b_lower'] == int(ref['dates_b_lower'])
                and row['significant_bootstrap_holm'] == bool(ref['significant_bootstrap_holm'])
                and row['significant_sign_test_holm'] == bool(ref['significant_sign_test_holm']))
        if not same:
            mismatches.append([row['model_a'], row['model_b']])
    passed = (file_hash == TABLE2_MAY_PAIRWISE['sha256'] and len(stored) == len(family['pairs']) and not mismatches)
    return {'file': TABLE2_MAY_PAIRWISE['path'], 'present': True, 'sha256': file_hash,
            'sha256_equals_recorded': file_hash == TABLE2_MAY_PAIRWISE['sha256'], 'pairs': len(family['pairs']),
            'mismatched_pairs': mismatches, 'passed': bool(passed)}


def dry_run_cross_checks(taxi, test, sampling_stats, results, predictions, levels, gate_predictions, gate_valid):
    rolling = json.loads((taxi / 'rolling_validation_2026-11-09/Results.json').read_text())
    fold = next(f for f in rolling['folds'] if f['validation_month'] == '2025-05')
    summary = json.loads((taxi / 'development/development_summary.json').read_text())
    may_counts = next(f for f in summary['filters_by_month'] if f['month'] == 5)
    stored_sample = pd.read_parquet(taxi / 'development/sample_2025_05.parquet')
    try:
        pd.testing.assert_frame_equal(test.reset_index(drop=True), stored_sample)
        sample_identical = True
    except AssertionError:
        sample_identical = False
    folds = pd.read_parquet(taxi / 'rolling_validation_2026-11-09/Fold_Predictions.parquet')
    may = folds.loc[folds['month'].eq(5)].reset_index(drop=True)
    p = results['primary_comparison']
    m = results['metrics']
    info = results['training_sets']['primary_expanding_window']
    close = lambda a, b: bool(np.isclose(a, b, rtol=0, atol=1e-10))
    checks = {
        'resampled_may_equals_saved_development_sample': sample_identical,
        'raw_rows_equal_development_summary': sampling_stats['raw'] == may_counts['raw'],
        'eligible_rows_equal_development_summary': sampling_stats['valid'] == may_counts['valid'],
        'training_rows_equal_rolling_fold': info['rows'] == fold['training_trips'],
        'purged_rows_equal_rolling_fold': info['purged_at_cutoff'] == fold['training_labels_purged_at_cutoff'],
        'max_abs_booster_prediction_difference_vs_rolling_fold':
            float(np.max(np.abs(predictions[PRIMARY_MODEL] - may['booster'].to_numpy()))),
        'max_abs_baseline_prediction_difference_vs_rolling_fold':
            float(np.max(np.abs(predictions[PRIMARY_COMPARATOR] - may['baseline'].to_numpy()))),
        'baseline_levels_equal_rolling_fold': bool(np.array_equal(levels, may['baseline_level'].to_numpy())),
        'booster_mae_equals_rolling_fold': close(m[PRIMARY_MODEL]['mae_minutes'], fold['model_mae_minutes']),
        'baseline_mae_equals_rolling_fold': close(m[PRIMARY_COMPARATOR]['mae_minutes'], fold['baseline_mae_minutes']),
        'difference_equals_rolling_fold': close(p['paired_by_trip']['mean_difference_minutes'],
                                                fold['difference_model_minus_baseline_minutes']),
        'p90_errors_equal_rolling_fold': close(m[PRIMARY_MODEL]['p90_absolute_error_minutes'], fold['model_p90_absolute_error_minutes'])
                                         and close(m[PRIMARY_COMPARATOR]['p90_absolute_error_minutes'], fold['baseline_p90_absolute_error_minutes']),
        'day_interval_equals_rolling_fold': bool(np.allclose(p['day_cluster_bootstrap']['difference_ci95_minutes'],
                                                             fold['paired_date_bootstrap_95_minutes'], rtol=0, atol=1e-10)),
        'fallback_counts_equal_rolling_fold': results['baseline_fallback_counts'][PRIMARY_COMPARATOR] == fold['baseline_fallback_counts'],
        'unseen_routes_equal_rolling_fold': results['test_sample']['routes_unseen_in_primary_training'] == fold['unseen_validation_routes'],
        **{f'code_check_{k}': v for k, v in results['sanity_checks'].items()},
        # With May as the test month the primary and anchor training sets coincide, so the anchor fits must equal
        # the corresponding primary fits exactly.
        'code_check_anchor_booster_equals_primary_booster_when_sets_coincide':
            bool(np.array_equal(predictions['anchor_boosting_leaves31'], predictions[PRIMARY_MODEL])),
        'code_check_anchor_no_month_equals_no_month_when_sets_coincide':
            bool(np.array_equal(predictions[ANCHOR_NO_MONTH], predictions[SECONDARY_MONTH_MODEL])),
    }
    table2 = table2_reproduction_check(gate_predictions, gate_valid)
    checks['table2_method_reproduces_report_pairwise_tests_on_may'] = table2['passed']
    passed = all(v for k, v in checks.items() if not k.startswith('max_abs')) and \
        all(v <= REPRODUCTION_TOLERANCE for k, v in checks.items() if k.startswith('max_abs'))
    return {'reference': 'rolling_validation_2026-11-09/Results.json fold 2025-05, Fold_Predictions.parquet, '
                         'development/development_summary.json, development/sample_2025_05.parquet, '
                         f'{TABLE2_MAY_PAIRWISE["path"]}',
            'checks': checks, 'table2_reproduction': table2, 'all_passed': bool(passed)}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def prepare_output(out, prefix, mode):
    forbidden = DEFAULT_OUT['final'] if mode == 'dry-run' else DEFAULT_OUT['dry-run']
    if out.resolve() == forbidden.resolve():
        raise Refusal(f'{mode} may not write into {forbidden.name}/.')
    if out.resolve() == TEST_DATA_DIR.resolve():
        raise Refusal('No run may write into test_data/.')
    out.mkdir(parents=True, exist_ok=True)
    if (out / f'{prefix}Completed.json').exists():
        raise Refusal(f'{out} already holds a completed run; completed runs are never overwritten.')


def run_pipeline(mode, taxi, out):
    dry = mode == 'dry-run'
    prefix = 'DRY_RUN_' if dry else ''
    run_mode = 'DRY RUN' if dry else 'FINAL'
    label = DRY_RUN_LABEL if dry else FINAL_LABEL
    if not dry:
        # The final evaluation runs once, into final_run/ (plan Sections 7 and 8).
        if out != DEFAULT_OUT['final'].resolve():
            raise Refusal(f'final writes only into {DEFAULT_OUT["final"].name}/ (plan Section 8); omit --out.')
        finished = completed_final_runs()
        if finished:
            raise Refusal(f'A completed final run already exists ({", ".join(finished)}); the final evaluation runs '
                          'once and a completed run is never repeated.')
    freeze = check_freeze(required=not dry)
    versions = load_stack(taxi)
    prepare_output(out, prefix, mode)
    log = Log(out / f'{prefix}Console.log')
    log(f'RUN START {now_utc()} mode={run_mode} script_sha256={sha256(SCRIPT)}')
    try:
        if dry:
            log('NOTE', label)
        inputs = verify_development_inputs(taxi)
        log('GATE development inputs: SHA-256 match recorded values')
        manhattan = manhattan_zones(taxi)
        samples, audits = load_development_samples(taxi, manhattan)
        gate, gate_predictions, gate_valid = reproduction_gate(taxi, samples, log)
        # The June training sets, computed from the development samples only (both modes check them).
        final_training = describe_final_training(samples)
        if final_training['matches_expected_counts'] is not True:
            raise Refusal(f'Final training-set sizes differ from the plan: {final_training["found_counts"]}')
        log('GATE final training-set sizes equal the plan', json.dumps(final_training['found_counts']))

        test_month = DRY_RUN_TEST_MONTH if dry else FINAL_TEST_MONTH
        if dry:
            raw = taxi / DRY_RUN_RAW['path']
            actual = {'bytes': raw.stat().st_size, 'sha256': sha256(raw)}
            if actual != {'bytes': DRY_RUN_RAW['bytes'], 'sha256': DRY_RUN_RAW['sha256']}:
                raise Refusal('The May raw file differs from development/source_manifest.json.')
            source = {'path': str(raw), **actual, 'recorded_in': 'development/source_manifest.json',
                      'role': 'stand-in for the June 2025 test file'}
        else:
            source = verify_test_source(freeze['marker'])
            raw = Path(source['path'])
        log('GATE test source: size and SHA-256 match the record', json.dumps({k: source[k] for k in ('bytes', 'sha256')}))

        plan_path = HERE / (freeze['marker']['plan_file'] if freeze.get('present') and 'marker' in freeze else DEFAULT_PLAN_NAME)
        record = {
            'run_mode': run_mode, 'label': label, 'created_utc': now_utc(),
            'script_sha256': sha256(SCRIPT),
            'plan': {'file': plan_path.name, 'sha256': sha256(plan_path) if plan_path.exists() else None,
                     'sha256_without_status_line': plan_sha256_without_status_line(plan_path) if plan_path.exists() else None,
                     'status_line': first_status_line(plan_path.read_text()) if plan_path.exists() else None},
            'freeze': {k: v for k, v in freeze.items()},
            'environment': versions,
            'test_month': f'{YEAR}-{test_month:02d}',
            'test_source': source,
            'test_file_download_record': TEST_FILE_DOWNLOAD_RECORD,
            'development_inputs': inputs,
            'development_sample_audits': audits,
            'reproduction_gate': gate,
            'final_training_sets': final_training,
            'gates': {
                'Library versions equal development': 'passed',
                'Development inputs match recorded SHA-256': 'passed',
                f'Stored development predictions reproduced exactly ({gate["models_compared"]} fits: 7 main models, '
                f'4 feature controls, 6 learning-curve subsets; subset row IDs equal)': 'passed',
                'Final (June) training-set sizes equal the plan, from the development samples': 'passed',
            },
        }
        if dry:
            record['june_test_file'] = {
                'opened_by_this_run': False,
                'post_freeze_copy_present_in_test_data': TEST_FILE_PATH.exists(),
                'note': 'The dry run never opens, hashes or lists the sealed June file; it only checks whether the '
                        'post-freeze copy path in test_data/ exists.'}
            record['gates']['Stand-in test file (May 2025 raw) matches development/source_manifest.json'] = 'passed'
            record['gates']['FROZEN.json'] = ('valid' if freeze['valid'] else
                                              'absent; final mode would refuse' if not freeze['present'] else
                                              'invalid; final mode would refuse')
        else:
            record['gates']['June file size and SHA-256 match Test_Source_Record.json and the download record'] = 'passed'
            record['gates']['Test_Source_Record.json was written after the freeze that FROZEN.json names'] = 'passed'
            record['gates']['FROZEN.json matches the plan and this script'] = 'passed'
            record['gates']['No completed final run exists in this folder'] = 'passed'
        if dry:
            try:
                check_freeze(required=True)
                record['final_mode_gate'] = {'would_run': True}
            except Refusal as refusal:
                record['final_mode_gate'] = {'would_run': False, 'refusal': str(refusal)}
        record_path = out / f'{prefix}Run_Record.json'
        if record_path.exists():
            # Keep the record of every earlier attempt in this folder (plan Section 7).
            stamp = datetime.fromtimestamp(record_path.stat().st_mtime, timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            kept = out / f'{prefix}Run_Record_earlier_attempt_{stamp}.json'
            record_path.replace(kept)
            log('NOTE the Run_Record.json of an earlier attempt was kept as', kept.name)
        save_json(record_path, record)
        log('RECORD written before the test data were read:', f'{prefix}Run_Record.json')

        test, sampling_stats = sample_month(raw, test_month, manhattan)
        log('SAMPLE', json.dumps(sampling_stats))
        test_audit = audit_sample(test, test_month, manhattan)
        if not dry:
            test.to_parquet(out / f'Test_Sample_{YEAR}_{test_month:02d}.parquet', index=False)

        results, table, groups, predictions = evaluate(samples, test, test_month, run_mode, log)
        results = {'run_mode': run_mode, 'label': label, 'created_utc': now_utc(),
                   'test_month': f'{YEAR}-{test_month:02d}', 'sampling': sampling_stats,
                   'test_sample_audit': test_audit, **results}
        extra = []
        if dry:
            cross = dry_run_cross_checks(taxi, test, sampling_stats, results, predictions,
                                         table['baseline_level'].to_numpy(), gate_predictions, gate_valid)
            results['dry_run_cross_checks'] = cross
            extra = ['## Dry-run cross-checks against stored development results', '',
                     f'All passed: {"yes" if cross["all_passed"] else "NO"}. Reference: {cross["reference"]}.', '',
                     '| Check | Value |', '|---|---|']
            extra += [f'| {k} | {("yes" if v else "no") if isinstance(v, bool) else v} |' for k, v in cross['checks'].items()]
            gate_state = record['final_mode_gate']
            extra += ['', 'Final-mode gate in this folder: '
                      + ('final mode would run.' if gate_state['would_run'] else f'final mode refuses. Reason: {gate_state["refusal"]}'), '']
        save_json(out / f'{prefix}Results.json', results)
        table.to_parquet(out / f'{prefix}Test_Predictions.parquet', index=False)
        groups.to_csv(out / f'{prefix}Group_Metrics.csv', index=False)
        write_summary(out / f'{prefix}Summary.md', run_mode, label, record, results, extra)
        outputs = sorted(p.name for p in out.iterdir() if p.is_file() and p.name.startswith(prefix)
                         and p.name not in (f'{prefix}Completed.json', f'{prefix}Console.log'))
        completed = {'run_mode': run_mode, 'label': label, 'completed_utc': now_utc(),
                     'script_sha256': sha256(SCRIPT), 'plan_sha256': record['plan']['sha256'],
                     'plan_sha256_without_status_line': record['plan']['sha256_without_status_line'],
                     'outputs_sha256': {name: sha256(out / name) for name in outputs}}
        if dry:
            completed['dry_run_cross_checks_all_passed'] = results['dry_run_cross_checks']['all_passed']
        save_json(out / f'{prefix}Completed.json', completed)
        log(f'RUN COMPLETE {now_utc()}')
    except Exception as error:
        log(f'RUN FAILED {now_utc()}: {type(error).__name__}: {error}')
        raise


def describe_final_training(samples):
    primary_train, primary = build_training_set(samples, range(1, FINAL_TEST_MONTH), FINAL_TEST_MONTH)
    anchor_train, anchor = build_training_set(samples, ANCHOR_TRAINING_MONTHS, FINAL_TEST_MONTH)
    subsets = nested_subsets(primary_train)
    learning_curve = {}
    for numerator, denominator in LEARNING_CURVE_FRACTIONS:
        sizes = {int(len(subsets[(numerator, denominator, seed)])) for seed in LEARNING_CURVE_SEEDS}
        first = subsets[(numerator, denominator, LEARNING_CURVE_SEEDS[0])]
        by_month = primary_train.loc[first, 'month'].value_counts().sort_index()
        learning_curve[f'{numerator}/{denominator}'] = {
            'rows': sizes.pop() if len(sizes) == 1 else sorted(sizes),
            'rows_by_pickup_month': {f'{YEAR}-{int(k):02d}': int(v) for k, v in by_month.items()}}
    found = {'primary_rows': primary['rows'], 'primary_purged_at_cutoff': primary['purged_at_cutoff'],
             'anchor_rows': anchor['rows'], 'anchor_purged_at_cutoff': anchor['purged_at_cutoff'],
             'learning_curve_rows': {k: v['rows'] for k, v in learning_curve.items()}}
    routes = primary_train.groupby(ROUTE).size()
    cells = primary_train.groupby([*ROUTE, 'hour_of_week']).size()
    slots = primary_train['hour_of_week'].value_counts().reindex(range(HOURS_OF_WEEK), fill_value=0)
    first_instant = pd.Timestamp(year=YEAR, month=1, day=1)
    cutoff = pd.Timestamp(year=YEAR, month=FINAL_TEST_MONTH, day=1)
    return {'primary_expanding_window': primary, 'anchor_january_april': anchor,
            'learning_curve_subsets': learning_curve,
            'primary_training_distinct_routes': int(len(routes)),
            'primary_training_routes_with_at_least_5_trips': int((routes >= 5).sum()),
            'primary_training_trips_per_route': {'median': float(routes.median()), 'mean': float(routes.mean()),
                                                 'max': int(routes.max())},
            'primary_training_calendar_hours': int((cutoff - first_instant) / pd.Timedelta(hours=1)),
            'primary_training_route_hour_of_week_cells': int(len(cells)),
            'primary_training_route_hour_of_week_cells_with_at_least_10_trips': int((cells >= 10).sum()),
            'primary_training_trips_in_route_hour_of_week_cells_with_at_least_10_trips': int(cells[cells >= 10].sum()),
            'primary_training_trips_per_hour_of_week_slot': {
                'slots': HOURS_OF_WEEK, 'min': int(slots.min()), 'median': float(slots.median()), 'max': int(slots.max()),
                f'slots_with_at_least_{WEEKLY_FACTOR_MIN_TRIPS}_trips': int((slots >= WEEKLY_FACTOR_MIN_TRIPS).sum())},
            'expected_counts_in_script': EXPECTED_FINAL_TRAINING, 'found_counts': found,
            'matches_expected_counts': found == EXPECTED_FINAL_TRAINING}


def command_preview(taxi):
    load_stack(taxi)
    inputs = verify_development_inputs(taxi)
    samples, _ = load_development_samples(taxi, manhattan_zones(taxi))
    preview = describe_final_training(samples)
    result = {'label': 'PREVIEW - computed from the saved January-May 2025 development samples only; '
                       'no test-month data were read.',
              'created_utc': now_utc(), 'script_sha256': sha256(SCRIPT),
              'test_month': f'{YEAR}-{FINAL_TEST_MONTH:02d}',
              'rule': 'Training trips are the saved development samples whose drop-off precedes the first instant '
                      'of the test month (the November 9 rolling-validation rule).',
              **preview, 'development_inputs_sha256': inputs['sha256']}
    save_json(PREVIEW_FILE, result)
    print(json.dumps(result, indent=2))


def command_freeze(plan_name, confirmed, frozen_by, allow_cross_check_differences=False):
    if not confirmed:
        raise Refusal('Freezing follows the reading of the staff feedback; '
                      'pass --confirm-staff-feedback-read to proceed.')
    if not (frozen_by or '').strip():
        raise Refusal('Name who carries out the freeze with --frozen-by (recorded in FROZEN.json).')
    if FROZEN_FILE.exists():
        raise Refusal('FROZEN.json already exists. Keep it; to re-freeze after a documented change, '
                      'rename it to FROZEN_superseded_<n>.json first (README.md).')
    plan = HERE / plan_name
    if Path(plan_name).name != plan_name or not plan.is_file():
        raise Refusal(f'Plan file not found in this folder: {plan_name!r}')
    line = first_status_line(plan.read_text()) or ''
    if not line.startswith('Status: FROZEN'):
        raise Refusal(f'Edit the first status line of {plan_name} to start with "Status: FROZEN" before freezing.')
    script_hash = sha256(SCRIPT)
    plan_core = plan_sha256_without_status_line(plan)
    dry_runs = sorted(p for p in HERE.glob('*/DRY_RUN_Completed.json')
                      if json.loads(p.read_text()).get('script_sha256') == script_hash)
    if not dry_runs:
        raise Refusal('No completed dry run exists for this exact script. Run `dry-run --out dry_run_<date>` first.')
    passed = [p for p in dry_runs if json.loads(p.read_text()).get('dry_run_cross_checks_all_passed') is True]
    if not passed and not allow_cross_check_differences:
        raise Refusal('The dry run of this script did not reproduce every stored development result. If that is the '
                      'intended effect of a documented plan change, pass --allow-cross-check-differences.')
    same_plan = [p for p in (passed or dry_runs)
                 if json.loads(p.read_text()).get('plan_sha256_without_status_line') == plan_core]
    if not same_plan:
        raise Refusal(f'{plan_name} differs from the plan of every completed dry run of this script (apart from the '
                      'status line). Run a new dry run of the plan as it stands, then freeze.')
    evidence = same_plan[0]
    # Metadata only: the sealed June file is not opened when freezing.
    if not SEALED_TEST_FILE.is_file():
        raise Refusal(f'The sealed June file {SEALED_TEST_FILE.relative_to(PROJECT_ROOT)} is missing; stop and report '
                      '(plan Section 2).')
    stat = SEALED_TEST_FILE.stat()
    if stat.st_size != TEST_FILE_DOWNLOAD_RECORD['bytes']:
        raise Refusal(f'The sealed June file has {stat.st_size} bytes according to its metadata, not the '
                      f'{TEST_FILE_DOWNLOAD_RECORD["bytes"]} recorded at download; stop and report (plan Section 2).')
    sealed = {'path': str(SEALED_TEST_FILE.relative_to(PROJECT_ROOT)), 'present': True,
              'bytes_from_file_metadata': stat.st_size, 'mode': oct(stat.st_mode & 0o777),
              'size_equals_download_record': True}
    # The June copy in test_data/. A first freeze requires that no copy and no test-source record exist. A re-freeze
    # (plan Section 7) accepts them only when the record was written after one of the superseded freezes and the
    # copy still matches both the record and the download record (its bytes are hashed, never parsed).
    superseded = {}
    for path in sorted(HERE.glob('FROZEN_superseded_*.json')):
        try:
            superseded[path.name] = json.loads(path.read_text())
        except ValueError:
            raise Refusal(f'{path.name} is not valid JSON.')
    copy_present = TEST_FILE_PATH.exists()
    record = json.loads(TEST_RECORD_FILE.read_text()) if TEST_RECORD_FILE.exists() else None
    refreeze = None
    if not superseded:
        if copy_present:
            raise Refusal(f'{TEST_FILE_PATH.relative_to(HERE)} already exists. The plan copies the sealed June file '
                          'into test_data/ only after freezing (Section 8); remove the early copy, then freeze.')
        if record is not None:
            raise Refusal('Test_Source_Record.json exists, but no superseded freeze does; report the problem.')
    else:
        refreeze = {'superseded_markers': sorted(superseded), 'test_copy_present': copy_present,
                    'test_source_record_present': record is not None}
        if record is not None:
            original = sorted(name for name, earlier in superseded.items()
                              if earlier.get('frozen_utc') == record.get('frozen_utc'))
            recorded, record_freeze = utc_epoch(record.get('recorded_utc')), utc_epoch(record.get('frozen_utc'))
            if not original or recorded is None or record_freeze is None or recorded <= record_freeze:
                raise Refusal('Test_Source_Record.json was not written after one of the superseded freezes; do not '
                              'use the June copy. Report the problem.')
            refreeze.update({'test_source_record_frozen_utc': record['frozen_utc'],
                             'test_source_record_written_after': original[0],
                             'test_source_record_utc': record['recorded_utc']})
        if copy_present:
            if record is None:
                raise Refusal('A June copy exists in test_data/ but Test_Source_Record.json does not; remove the copy, '
                              'then freeze.')
            actual = {'bytes': TEST_FILE_PATH.stat().st_size, 'sha256': sha256(TEST_FILE_PATH)}
            if (actual['bytes'] != record.get('bytes') or actual['sha256'] != record.get('sha256')
                    or actual['bytes'] != TEST_FILE_DOWNLOAD_RECORD['bytes']
                    or actual['sha256'] != TEST_FILE_DOWNLOAD_RECORD['sha256']):
                raise Refusal('The June copy in test_data/ differs from Test_Source_Record.json or the download '
                              'record; nothing was frozen. Report the mismatch.')
            refreeze['test_copy'] = {**actual, 'predates_this_freeze': True,
                                     'matches_test_source_record_and_download_record': True}
    if refreeze and record is not None:
        statement = ('Re-freeze after a documented technical correction (plan Section 7). The June copy was recorded '
                     f'after the superseded freeze {refreeze["test_source_record_written_after"]}; every earlier attempt '
                     'is logged in final_run/Console.log. No analysis choice changed after June data were read.')
    else:
        statement = ('Frozen after the staff proposal feedback had been read and before any June 2025 trip record was '
                     'read. The June file had been downloaded on 2026-11-21 (about 07:59 CST) and sealed unopened; see '
                     'plan Section 2.')
    marker = {'plan_file': plan_name, 'plan_sha256': sha256(plan), 'plan_sha256_without_status_line': plan_core,
              'plan_status_line': line, 'script_file': SCRIPT.name,
              'script_sha256': script_hash, 'dry_run_evidence': str(evidence.relative_to(HERE)),
              'dry_run_cross_checks_all_passed': bool(passed),
              'dry_run_plan_equals_this_plan_apart_from_status_line': True,
              'frozen_utc': now_utc(), 'frozen_by': frozen_by.strip(),
              'staff_feedback': 'Proposal_Feedback_2026-11-21.txt (pasted by the student on 2026-11-21); plan Section 9',
              'test_file_download_record': TEST_FILE_DOWNLOAD_RECORD,
              'sealed_test_file_at_freeze': sealed,
              'test_copy_present_at_freeze': copy_present,
              'refreeze': refreeze,
              'statement': statement}
    save_json(FROZEN_FILE, marker)
    print(json.dumps(marker, indent=2))


def command_record_test_source():
    freeze = check_freeze(required=True)
    if TEST_RECORD_FILE.exists():
        raise Refusal('Test_Source_Record.json already exists and is never overwritten.')
    if not TEST_FILE_PATH.is_file():
        raise Refusal(f'Copy the sealed file {SEALED_TEST_FILE} to {TEST_FILE_PATH} first (README.md).')
    actual = {'bytes': TEST_FILE_PATH.stat().st_size, 'sha256': sha256(TEST_FILE_PATH)}
    if (actual['bytes'] != TEST_FILE_DOWNLOAD_RECORD['bytes']
            or actual['sha256'] != TEST_FILE_DOWNLOAD_RECORD['sha256']):
        raise Refusal(f'The copy in test_data/ differs from the download record (found {actual}); '
                      'nothing was recorded. Do not open the file; report the mismatch.')
    record = {'name': TEST_FILE_NAME, 'url': TEST_FILE_URL, 'source_page': SOURCE_PAGE, 'path': str(TEST_FILE_PATH),
              **actual, 'matches_download_record': True, 'download_record': TEST_FILE_DOWNLOAD_RECORD,
              'recorded_utc': now_utc(), 'frozen_utc': freeze['marker']['frozen_utc'],
              'note': 'Only the file size and SHA-256 were read; the records were not opened.'}
    save_json(TEST_RECORD_FILE, record)
    print(json.dumps(record, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['preview', 'dry-run', 'freeze', 'record-test-source', 'final'])
    parser.add_argument('--taxi-root', type=Path, default=DEFAULT_TAXI_ROOT)
    parser.add_argument('--out', type=Path, default=None, help='output folder for dry-run or final')
    parser.add_argument('--plan', default=DEFAULT_PLAN_NAME, help='plan file name for freeze')
    parser.add_argument('--confirm-staff-feedback-read', action='store_true')
    parser.add_argument('--frozen-by', default=None, help='who carries out the freeze (recorded in FROZEN.json)')
    parser.add_argument('--allow-cross-check-differences', action='store_true',
                        help='freeze even though the dry run no longer reproduces every stored development result')
    args = parser.parse_args()
    taxi = args.taxi_root.resolve()
    try:
        if args.command == 'preview':
            command_preview(taxi)
        elif args.command == 'freeze':
            command_freeze(args.plan, args.confirm_staff_feedback_read, args.frozen_by,
                           args.allow_cross_check_differences)
        elif args.command == 'record-test-source':
            command_record_test_source()
        else:
            out = (args.out or DEFAULT_OUT[args.command]).resolve()
            run_pipeline(args.command, taxi, out)
    except Refusal as refusal:
        print(f'REFUSED ({args.command}): {refusal}', file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
