#!/usr/bin/env python3
"""Independent check of the CS441 June 2025 final evaluation (frozen plan, one final run).

Written on 2026-11-21 by an independent checker (a Claude Code subagent in a workflow run; not the agent that froze
the plan and ran the evaluation). It never imports or executes run_final_evaluation.py, never parses the raw June
file (it only hashes the copy and the sealed file), and writes only into --out (final_2026-11-21/independent_check/).

Part 1 (standard library): FROZEN.json against the plan and script as they are now; the freeze / copy / record / run
order from the logs and file-system times; the June copy against the sealed hash; the run-once evidence; the presence
of every output listed in plan Section 8.
Part 2 (pinned runtime from taxi/.runtime, two numerical threads): the June numbers recomputed with this file's own
code from the saved per-trip predictions (final_run/Test_Predictions.parquet) and compared with final_run/Results.json,
with the lines of final_run/Summary.md and with the numbers quoted in the run summary. Bootstrap intervals use the
plan's generator, seed and draws (numpy default_rng(4411025), 10,000 draws; the trip bootstrap drawn in chunks of 100
draws, as the plan's script draws them) so that they can be compared exactly; sums, quantiles, t and binomial
p-values, Holm adjustment and statements are computed here independently.
Part 3 (reproduction only, no new analysis, no analysis choice): the frozen model settings refitted on the saved
development samples and applied to the saved June test sample (final_run/Test_Sample_2025_06.parquet), to confirm that
the stored per-trip predictions are what the frozen configuration produces.

Run (one process, two numerical threads), from any folder:
  /opt/homebrew/bin/python3.12 -I -B independent_check.py --project-root <CS441/Final_Project> --out <independent_check>
"""
import os

for _var in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS',
             'NUMEXPR_NUM_THREADS'):
    os.environ[_var] = '2'
import sys

sys.dont_write_bytecode = True
import argparse
import datetime as dt
import hashlib
import json
import math
import re
import socket
import time
from fractions import Fraction
from pathlib import Path


def _blocked(*_a, **_k):
    raise RuntimeError('independent_check.py works offline; a network connection attempt was blocked.')


class _OfflineSocket(socket.socket):
    def connect(self, *_a, **_k):
        _blocked()

    def connect_ex(self, *_a, **_k):
        _blocked()


socket.socket = _OfflineSocket
socket.create_connection = _blocked
socket.getaddrinfo = _blocked

SF_DATALESS = 0x40000000           # macOS: file content is in iCloud only; reading it would fetch it
SEALED_SHA256 = '1bea7f5b09c744414451fa7fef09fbc5a393ffb1621c859be6ba0df23a14e1b6'
SEALED_BYTES = 73542954
# Values quoted in the run summary handed to this checker.
CLAIMED = {
    'frozen_json_sha256': '5250bdc31c65ffc149ad98d4b82c21d191e8d5afe1571fb695e26367ea133f10',
    'plan_sha256': '771058869c004f9bd8f4a22d0bbc4f80e8f14b1e50dbeeeae6e1097e117dc1f5',
    'plan_sha256_without_status_line': '365bb78850d888c348fbbd1a0f368dadfc407d7b2882a0b57fcb27912db87504',
    'script_sha256': 'e745e9e13c4fcd2a529f543ec4c621b32be07f1820b5b191afcf992c0375fad8',
    'frozen_utc': '2026-11-21T22:08:55.715195+00:00',
}
# Development inputs, copied from RECORDED_SHA256 in the frozen script (used only by part 3).
RECORDED_INPUTS = {
    'development/sample_2025_01.parquet': '6f577d4b7d189d5e84ddfb5c966c91f5f2ee354af6931183caf68688a540f411',
    'development/sample_2025_02.parquet': 'f2bd75d435c3a29b2f1a4fc47e9784d412879e15da4004b1e9b68310ccc10aae',
    'development/sample_2025_03.parquet': '50a40c9460da0612b4a1414237631fe01fe81397721c37dc9128a68da499674d',
    'development/sample_2025_04.parquet': '6f6ab1200f720bbcc97d8a67c46fc0623758dd2cf757ba1760ea9e48f9468e56',
    'development/sample_2025_05.parquet': '0cf3cbe507c14449623acf97da49948cb745cd26f5b8225ce5dd5a3125dc820a',
    'data/raw/taxi_zone_lookup.csv': '1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed',
}
MAIN = ['global_median', 'route_median', 'route_hour_median', 'route_block_weekend_median', 'ridge',
        'boosting_leaves15', 'boosting_leaves31']
PRIMARY, COMPARATOR = 'boosting_leaves31', 'route_block_weekend_median'
PEAK_HOURS = (7, 8, 9, 16, 17, 18, 19)
SEED, DRAWS, TRIP_CHUNK = 4411025, 10000, 100
DISPLAY = {
    'global_median': 'Global median', 'route_median': 'Route median', 'route_hour_median': 'Route + hour median',
    'route_block_weekend_median': 'Route + 3-hour block + weekend median', 'ridge': 'Ridge, one-hot inputs',
    'boosting_leaves15': 'Boosting, 15 leaves', 'boosting_leaves31': 'Boosting, 31 leaves',
    'zones_only': 'Boosting, zones only', 'no_destination': 'Boosting, without destination zone',
    'no_origin': 'Boosting, without pickup zone', 'no_month': 'Boosting, without month',
    'route_hour_of_week_median': 'Route + hour-of-week median (cyclical)',
    'route_median_weekly_factor': 'Route median x city-wide hour-of-week factor (pooled weekly cycle)',
    'anchor_boosting_leaves31': 'Boosting, 31 leaves, January-April training',
    'anchor_route_block_weekend_median': 'Route + block + weekend median, January-April training',
    'anchor_no_month': 'Boosting, without month, January-April training',
}
PICKUP, DROPOFF = 'tpep_pickup_datetime', 'tpep_dropoff_datetime'
ROUTE = ['PULocationID', 'DOLocationID']
FEATURES = [*ROUTE, 'hour', 'weekday', 'month']
TRIP_KEY = [PICKUP, DROPOFF, *ROUTE]
Y = 'duration_minutes'


# ---------------------------------------------------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------------------------------------------------
class Recorder:
    def __init__(self):
        self.lines, self.checks, self.mismatches = [], [], []

    def say(self, *parts):
        line = ' '.join(str(p) for p in parts)
        print(line, flush=True)
        self.lines.append(line)

    def check(self, section, name, ok, detail=None):
        ok = bool(ok)
        self.checks.append({'section': section, 'check': name, 'ok': ok, 'detail': detail})
        self.say(f'[{"PASS" if ok else "FAIL"}] {section}: {name}' + ('' if detail is None else f' | {detail}'))
        if not ok:
            self.mismatches.append(f'{section}: {name}' + ('' if detail is None else f' | {detail}'))
        return ok

    def note(self, section, name, detail):
        self.checks.append({'section': section, 'check': name, 'ok': None, 'detail': detail})
        self.say(f'[INFO] {section}: {name} | {detail}')


def jsonable(value):
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if hasattr(value, 'item') and not isinstance(value, (str, bytes)):
        try:
            return value.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


# ---------------------------------------------------------------------------------------------------------------------
# Standard-library helpers
# ---------------------------------------------------------------------------------------------------------------------
def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def iso_ns(ns):
    return dt.datetime.fromtimestamp(ns / 1e9, tz=dt.timezone.utc).isoformat()


def stat_info(path):
    st = os.stat(path)
    return {'size': st.st_size, 'mode': oct(st.st_mode & 0o777), 'flags': st.st_flags,
            'dataless': bool(st.st_flags & SF_DATALESS),
            'atime_utc': iso_ns(st.st_atime_ns), 'mtime_utc': iso_ns(st.st_mtime_ns),
            'ctime_utc': iso_ns(st.st_ctime_ns),
            'birthtime_utc': dt.datetime.fromtimestamp(st.st_birthtime, tz=dt.timezone.utc).isoformat()}


def plan_core_hash(path):
    """The plan's own definition: SHA-256 of the plan bytes with the first line starting with 'Status:' removed."""
    lines = Path(path).read_bytes().split(b'\n')
    for index, line in enumerate(lines):
        if line.strip().startswith(b'Status:'):
            del lines[index]
            break
    return hashlib.sha256(b'\n'.join(lines)).hexdigest()


def utc(text):
    return dt.datetime.fromisoformat(text).astimezone(dt.timezone.utc)


MONTHS = {m: i + 1 for i, m in enumerate(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct',
                                          'Nov', 'Dec'])}


def shell_utc(line):
    """Parse the UTC half of a `date` stamp such as '... / Sat Nov 21 22:09:03 UTC 2026'."""
    match = re.search(r'(\w{3}) (\w{3}) +(\d+) (\d{2}):(\d{2}):(\d{2}) UTC (\d{4})', line)
    if not match:
        return None
    _, mon, day, hh, mm, ss, year = match.groups()
    return dt.datetime(int(year), MONTHS[mon], int(day), int(hh), int(mm), int(ss), tzinfo=dt.timezone.utc)


def tree_snapshot(roots):
    snap = {}
    for root in roots:
        root = Path(root)
        if not root.exists():
            continue
        if root.is_file():
            st = os.lstat(root)
            snap[str(root)] = [st.st_size, st.st_mtime_ns]
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                path = os.path.join(dirpath, name)
                try:
                    st = os.lstat(path)
                except FileNotFoundError:
                    continue
                snap[path] = [st.st_size, st.st_mtime_ns]
    return snap


# ---------------------------------------------------------------------------------------------------------------------
# Statistics written for this check (independent of the plan's script)
# ---------------------------------------------------------------------------------------------------------------------
def _betacf(a, b, x):
    """Continued fraction of the incomplete beta function (modified Lentz)."""
    tiny, eps = 1e-300, 4e-16
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1_000_000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            return h
    raise RuntimeError('incomplete beta continued fraction did not converge')


def log_reg_inc_beta(a, b, x):
    """log I_x(a, b)."""
    if x <= 0.0:
        return -math.inf
    if x >= 1.0:
        return 0.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return log_front + math.log(_betacf(a, b, x)) - math.log(a)
    other = math.exp(log_front + math.log(_betacf(b, a, 1.0 - x)) - math.log(b))
    return math.log1p(-other) if other < 1.0 else -math.inf


def t_two_sided_p(t, df):
    """P(|T| >= |t|) for Student's t with df degrees of freedom: I_{df/(df+t^2)}(df/2, 1/2)."""
    x = df / (df + t * t)
    return math.exp(log_reg_inc_beta(df / 2.0, 0.5, x))


def t_quantile_upper(alpha_two_sided, df):
    """t such that P(|T| >= t) = alpha_two_sided (bisection on the function above)."""
    lo, hi = 0.0, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if t_two_sided_p(mid, df) > alpha_two_sided:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def sign_test_p(k, n):
    """Exact two-sided binomial test with p = 1/2 (symmetric, so twice the smaller tail, capped at 1)."""
    if n == 0:
        return None
    tail = sum(math.comb(n, i) for i in range(min(k, n - k) + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 2 ** n)))


def holm(p_values):
    ordered = sorted(p_values.items(), key=lambda item: item[1])
    total, running, adjusted = len(ordered), 0.0, {}
    for rank, (key, p) in enumerate(ordered):
        running = max(running, min(1.0, (total - rank) * p))
        adjusted[key] = running
    return adjusted


def quantiles(values, qs):
    """Linear interpolation between order statistics (the default definition of numpy.quantile), written here."""
    ordered = sorted(float(v) for v in values)
    count = len(ordered)
    out = []
    for q in qs:
        h = (count - 1) * q
        lo = int(math.floor(h))
        hi = min(lo + 1, count - 1)
        out.append(ordered[lo] + (h - lo) * (ordered[hi] - ordered[lo]))
    return out


def fmean(values):
    return math.fsum(values) / len(values)


# ---------------------------------------------------------------------------------------------------------------------
# Comparison of recomputed values with Results.json
# ---------------------------------------------------------------------------------------------------------------------
def close_p(a, b):
    if a is None or b is None:
        return a is None and b is None
    a, b = float(a), float(b)
    if a == b or max(a, b) < 1e-290:
        return True
    if min(a, b) <= 0.0:
        return False
    return abs(math.log(a) - math.log(b)) < 1e-6 or abs(a - b) < 1e-12


def compare_tree(path, mine, theirs, problems, counter):
    if isinstance(mine, dict):
        if not isinstance(theirs, dict):
            problems.append(f'{path}: Results.json has {type(theirs).__name__}')
            return
        for key, value in mine.items():
            if str(key).startswith('_'):
                continue
            if key not in theirs:
                problems.append(f'{path}.{key}: missing in Results.json')
                continue
            compare_tree(f'{path}.{key}', value, theirs[key], problems, counter)
        return
    if isinstance(mine, (list, tuple)):
        if not isinstance(theirs, list) or len(theirs) != len(mine):
            problems.append(f'{path}: length or type differs ({mine!r} vs {theirs!r})')
            return
        for index, (a, b) in enumerate(zip(mine, theirs)):
            compare_tree(f'{path}[{index}]', a, b, problems, counter)
        return
    counter[0] += 1
    key = path.rsplit('.', 1)[-1]
    if mine is None or isinstance(mine, (bool, str)):
        ok = mine == theirs
    elif isinstance(mine, int):
        ok = mine == theirs
    elif 'p_value' in key or 'holm' in key or key.startswith('sign_test_p') or key.endswith('_p'):
        ok = close_p(mine, theirs)
    elif key == 't_statistic':
        ok = theirs is not None and abs(mine - theirs) <= 1e-9 * max(1.0, abs(theirs))
    else:
        ok = theirs is not None and abs(float(mine) - float(theirs)) <= 1e-9
    if not ok:
        problems.append(f'{path}: recomputed {mine!r}, Results.json {theirs!r}')


def dig(tree, keys):
    for key in keys:
        tree = tree[key]
    return tree


# ---------------------------------------------------------------------------------------------------------------------
# Part 1: integrity
# ---------------------------------------------------------------------------------------------------------------------
def part1(rec, P):
    S = 'integrity'
    plan_dir = P['plan']
    frozen_path, plan_path, script_path = plan_dir / 'FROZEN.json', plan_dir / 'Final_Evaluation_Plan.md', \
        plan_dir / 'run_final_evaluation.py'
    frozen = json.loads(frozen_path.read_text())
    now = {'frozen_json_sha256': sha256_file(frozen_path), 'plan_sha256': sha256_file(plan_path),
           'plan_sha256_without_status_line': plan_core_hash(plan_path), 'script_sha256': sha256_file(script_path)}
    out = {'current_hashes': now}
    rec.check(S, 'FROZEN.json SHA-256 equals the value in the run summary',
              now['frozen_json_sha256'] == CLAIMED['frozen_json_sha256'], now['frozen_json_sha256'])
    for key in ('plan_sha256', 'plan_sha256_without_status_line', 'script_sha256'):
        rec.check(S, f'{key} of the file as it is now equals FROZEN.json', now[key] == frozen[key],
                  f'now {now[key]}, FROZEN.json {frozen[key]}')
        rec.check(S, f'{key} equals the run summary', now[key] == CLAIMED[key])
    status = next((line.strip() for line in plan_path.read_text().splitlines() if line.strip().startswith('Status:')),
                  None)
    rec.check(S, 'Plan status line starts with "Status: FROZEN" and equals FROZEN.json plan_status_line',
              bool(status) and status.startswith('Status: FROZEN') and status == frozen['plan_status_line'])
    rec.check(S, 'FROZEN.json names the plan and script files of this folder',
              frozen['plan_file'] == 'Final_Evaluation_Plan.md' and frozen['script_file'] == 'run_final_evaluation.py')
    rec.check(S, 'FROZEN.json frozen_utc equals the run summary', frozen['frozen_utc'] == CLAIMED['frozen_utc'],
              frozen['frozen_utc'])
    rec.check(S, 'FROZEN.json: no re-freeze, no June copy present at freeze, sealed file metadata recorded',
              frozen['refreeze'] is None and frozen['test_copy_present_at_freeze'] is False
              and frozen['sealed_test_file_at_freeze']['bytes_from_file_metadata'] == SEALED_BYTES
              and frozen['sealed_test_file_at_freeze']['mode'] == '0o444')
    record_dl = frozen['test_file_download_record']
    rec.check(S, 'FROZEN.json download record equals the sealed size and SHA-256',
              record_dl['bytes'] == SEALED_BYTES and record_dl['sha256'] == SEALED_SHA256)
    sealed_note = (P['root'] / 'final_test_data_2026-11-21' / 'README_SEALED.txt').read_text()
    rec.check(S, 'README_SEALED.txt (written at download) gives the same SHA-256 and size',
              f'SHA-256: {SEALED_SHA256}' in sealed_note and '73,542,954 bytes' in sealed_note)
    script_text, plan_text = script_path.read_text(), plan_path.read_text()
    rec.check(S, 'The frozen script and plan carry the sealed size and SHA-256',
              f"'bytes': {SEALED_BYTES}," in script_text and f"'sha256': '{SEALED_SHA256}'" in script_text
              and SEALED_SHA256 in plan_text and '73,542,954' in plan_text)

    # Dry-run evidence the freeze rests on.
    v3 = plan_dir / 'dry_run_2026-11-21_v3'
    v3_completed = json.loads((v3 / 'DRY_RUN_Completed.json').read_text())
    rec.check(S, 'Binding dry run v3: same script, same plan apart from the status line, all cross-checks passed',
              v3_completed['script_sha256'] == frozen['script_sha256']
              and v3_completed['plan_sha256_without_status_line'] == frozen['plan_sha256_without_status_line']
              and v3_completed['dry_run_cross_checks_all_passed'] is True
              and frozen['dry_run_evidence'] == 'dry_run_2026-11-21_v3/DRY_RUN_Completed.json')
    bad = [name for name, digest in v3_completed['outputs_sha256'].items() if sha256_file(v3 / name) != digest]
    rec.check(S, 'Dry run v3 outputs still match the hashes in its DRY_RUN_Completed.json', not bad, bad or None)
    v3_results = json.loads((v3 / 'DRY_RUN_Results.json').read_text())
    rec.check(S, 'Dry run v3 Results: all 21 cross-checks recorded as passed',
              v3_results['dry_run_cross_checks']['all_passed'] is True
              and len(v3_results['dry_run_cross_checks']['checks']) == 21,
              f"{len(v3_results['dry_run_cross_checks']['checks'])} cross-checks")
    v2_pred = sha256_file(plan_dir / 'dry_run_2026-11-21_v2' / 'DRY_RUN_Test_Predictions.parquet')
    v3_pred = sha256_file(v3 / 'DRY_RUN_Test_Predictions.parquet')
    rec.check(S, 'Dry runs v2 and v3 prediction files are byte-identical (README claim, 6856d31f...)',
              v2_pred == v3_pred and v3_pred.startswith('6856d31f'), v3_pred)
    for folder in ('dry_run_2026-11-21', 'dry_run_2026-11-21_v2', 'dry_run_2026-11-21_v3'):
        record = json.loads((plan_dir / folder / 'DRY_RUN_Run_Record.json').read_text())
        june = record.get('june_test_file', {})
        rec.check(S, f'{folder}: run record says the June file was not opened and no post-freeze copy existed',
                  june.get('opened_by_this_run') is False and june.get('post_freeze_copy_present_in_test_data') is False
                  and record.get('final_mode_gate', {}).get('would_run') is False,
                  {'created_utc': record['created_utc'], 'final_mode_gate': record.get('final_mode_gate')})
    superseded = plan_dir / 'superseded_reviewed_version_2026-11-21'
    rec.check(S, 'Superseded reviewed plan and script hash to the prefixes given in README (3f5c7d15, 1bb2aec3)',
              sha256_file(superseded / 'Final_Evaluation_Plan.md').startswith('3f5c7d15')
              and sha256_file(superseded / 'run_final_evaluation.py').startswith('1bb2aec3'))

    # Timeline from the logs, the records and file-system times (the pre-check snapshot holds times taken before this
    # checker read anything).
    snapshot_file = P['out'] / 'stat_snapshot_before_check.json'
    snapshot = {}
    if snapshot_file.exists():
        snapshot = {row['path']: row for row in json.loads(snapshot_file.read_text())['files']}

    def snap(path, field):
        row = snapshot.get(str(path))
        if row:
            return utc(row[field])
        info = stat_info(path)          # fallback: current time stamps (no read of the content)
        rec.note(S, 'Time stamp taken now, not from the pre-check snapshot', f'{path} {field}')
        return utc(info[field])

    run = plan_dir / 'final_run'
    logs = plan_dir / 'logs'
    t_freeze = utc(frozen['frozen_utc'])
    freeze_log = (logs / 'freeze_console_2026-11-21.txt').read_text()
    copy_log = (logs / 'copy_june_console_2026-11-21.txt').read_text().splitlines()
    record = json.loads((plan_dir / 'Test_Source_Record.json').read_text())
    attempts = (logs / 'Final_Run_Attempts.log').read_text()
    final_console = [l for l in (logs / 'final_console_2026-11-21.txt').read_text().splitlines() if l.strip()]
    console = [l for l in (run / 'Console.log').read_text().splitlines() if l.strip()]
    run_record = json.loads((run / 'Run_Record.json').read_text())
    results = json.loads((run / 'Results.json').read_text())
    completed = json.loads((run / 'Completed.json').read_text())
    start = next(utc(line.split()[2]) for line in console if line.startswith('RUN START'))
    complete = next(utc(line.split()[2]) for line in console if line.startswith('RUN COMPLETE'))
    test_data_dir_birth = dt.datetime.fromtimestamp(os.stat(plan_dir / 'test_data').st_birthtime, tz=dt.timezone.utc)
    final_dir_birth = dt.datetime.fromtimestamp(os.stat(run).st_birthtime, tz=dt.timezone.utc)
    sealed_path = P['root'] / 'final_test_data_2026-11-21' / 'yellow_tripdata_2025-06.parquet'
    events = [
        ('dry run v3 completed (DRY_RUN_Completed.json)', utc(v3_completed['completed_utc'])),
        ('script last modified (mtime)', snap(script_path, 'mtime_utc')),
        ('plan last modified (mtime; status line edit)', snap(plan_path, 'mtime_utc')),
        ('freeze console stamp (UTC, 1 s resolution)', shell_utc(freeze_log.splitlines()[0])),
        ('FROZEN.json frozen_utc', t_freeze),
        ('FROZEN.json birth time', snap(frozen_path, 'birthtime_utc')),
        ('copy started (copy console)', shell_utc(copy_log[0])),
        ('test_data/ folder created (birth time)', test_data_dir_birth),
        ('sealed file ctime (iCloud materialization during cp)', snap(sealed_path, 'ctime_utc')),
        ('copy finished (copy console)', shell_utc(next(l for l in copy_log if l.startswith('Copy finished')))),
        ('Test_Source_Record recorded_utc', utc(record['recorded_utc'])),
        ('attempt 1 entry written (Final_Run_Attempts.log)',
         dt.datetime.strptime('2026-11-21 ' + re.search(r'started .*?\((\d{2}:\d{2}:\d{2}) UTC\)', attempts).group(1),
                              '%Y-%m-%d %H:%M:%S').replace(tzinfo=dt.timezone.utc)),
        ('final command started (final console)', shell_utc(final_console[0])),
        ('final_run/ folder created (birth time)', final_dir_birth),
        ('RUN START (Console.log)', start),
        ('Run_Record created_utc (written before June records are read)', utc(run_record['created_utc'])),
        ('Test_Sample_2025_06.parquet birth time (first June-derived file)',
         snap(run / 'Test_Sample_2025_06.parquet', 'birthtime_utc')),
        ('Results created_utc', utc(results['created_utc'])),
        ('Completed completed_utc', utc(completed['completed_utc'])),
        ('RUN COMPLETE (Console.log)', complete),
        ('README.md last modified (after the run; not covered by FROZEN.json)', snap(plan_dir / 'README.md',
                                                                                    'mtime_utc')),
    ]
    out['timeline'] = [{'event': name, 'utc': when.isoformat() if when else None} for name, when in events]
    for name, when in events:
        rec.say(f'  timeline {when.isoformat() if when else "n/a":32s} {name}')
    t = dict(events)
    rec.check(S, 'Script and plan were last modified before the freeze, the plan 0.1 s before frozen_utc',
              t['script last modified (mtime)'] < t_freeze and t['plan last modified (mtime; status line edit)'] < t_freeze,
              f"plan mtime {t['plan last modified (mtime; status line edit)'].isoformat()}")
    rec.check(S, 'Binding dry run completed before the freeze',
              t['dry run v3 completed (DRY_RUN_Completed.json)'] < t_freeze)
    rec.check(S, 'FROZEN.json was created at frozen_utc (birth time within 1 s)',
              abs((t['FROZEN.json birth time'] - t_freeze).total_seconds()) < 1.0)
    rec.check(S, 'The sealed file was still an iCloud placeholder ("dataless") when the copy began after the freeze',
              'dataless' in copy_log[1] and 'final_test_data_2026-11-21/yellow_tripdata_2025-06.parquet' in copy_log[1],
              copy_log[1])
    order = ['FROZEN.json frozen_utc', 'copy started (copy console)', 'Test_Source_Record recorded_utc',
             'final command started (final console)', 'RUN START (Console.log)',
             'Run_Record created_utc (written before June records are read)',
             'Test_Sample_2025_06.parquet birth time (first June-derived file)', 'Results created_utc',
             'Completed completed_utc', 'RUN COMPLETE (Console.log)']
    rec.check(S, 'Order: freeze < copy < record-test-source < final start < Run_Record < first June-derived file < '
                 'Results < Completed < RUN COMPLETE', all(t[a] < t[b] for a, b in zip(order, order[1:])))
    rec.check(S, 'test_data/ was created after the freeze, and the sealed file was materialized (ctime) after it',
              test_data_dir_birth > t_freeze and t['sealed file ctime (iCloud materialization during cp)'] > t_freeze)
    rec.check(S, 'Test_Source_Record names this freeze and was written after it',
              record['frozen_utc'] == frozen['frozen_utc'] and utc(record['recorded_utc']) > t_freeze)

    # Run once.
    finals = []
    for path in sorted(plan_dir.rglob('Completed.json')):
        try:
            mode = json.loads(path.read_text()).get('run_mode')
        except ValueError:
            mode = 'unreadable'
        if mode != 'DRY RUN':
            finals.append(str(path.relative_to(plan_dir)))
    rec.check(S, 'Exactly one completed final run exists (final_run/Completed.json)',
              finals == ['final_run/Completed.json'], finals)
    earlier = [str(p.relative_to(plan_dir)) for p in plan_dir.rglob('*earlier_attempt*')]
    superseded_markers = [p.name for p in plan_dir.glob('FROZEN_superseded_*')]
    rec.check(S, 'No earlier-attempt run record and no superseded freeze marker exist', not earlier
              and not superseded_markers, {'earlier': earlier, 'superseded': superseded_markers})
    counts = {k: sum(line.startswith(k) for line in console) for k in ('RUN START', 'RUN COMPLETE', 'RUN FAILED')}
    rec.check(S, 'final_run/Console.log has one RUN START, one RUN COMPLETE and no RUN FAILED',
              counts == {'RUN START': 1, 'RUN COMPLETE': 1, 'RUN FAILED': 0}, counts)
    rec.check(S, 'The shell transcript of the final run equals Console.log between its header and footer',
              final_console[1:-2] == console and final_console[-2] == 'exit code: 0', final_console[-2])
    attempt_starts = re.findall(r'^Attempt (\d+): started', attempts, flags=re.M)
    rec.check(S, 'Final_Run_Attempts.log lists one attempt, exit code 0, no retry',
              attempt_starts == ['1'] and 'exit code 0' in attempts and 'no retry' in attempts, attempt_starts)
    expected_outputs = ['Completed.json', 'Console.log', 'Group_Metrics.csv', 'Results.json', 'Run_Record.json',
                        'Summary.md', 'Test_Predictions.parquet', 'Test_Sample_2025_06.parquet']
    present = sorted(p.name for p in run.iterdir())
    rec.check(S, 'final_run/ holds exactly the eight outputs of plan Section 8, all non-empty',
              present == expected_outputs and all((run / n).stat().st_size > 0 for n in expected_outputs), present)
    bad = [name for name, digest in completed['outputs_sha256'].items() if sha256_file(run / name) != digest]
    rec.check(S, 'Every output still matches the SHA-256 in final_run/Completed.json', not bad
              and len(completed['outputs_sha256']) == 6, bad or None)
    rec.check(S, 'Completed.json and Run_Record.json carry the frozen plan and script hashes; freeze valid at run time',
              completed['script_sha256'] == frozen['script_sha256'] and completed['plan_sha256'] == frozen['plan_sha256']
              and run_record['plan']['sha256'] == frozen['plan_sha256']
              and run_record['script_sha256'] == frozen['script_sha256'] and run_record['freeze']['valid'] is True
              and run_record['test_source']['sha256'] == SEALED_SHA256)

    # June copy and sealed file: hashes, with access times before and after this checker's own read.
    copy_path = plan_dir / 'test_data' / 'yellow_tripdata_2025-06.parquet'
    june = {}
    for label, path in (('copy', copy_path), ('sealed', sealed_path)):
        before = stat_info(path)
        info = {'before_this_read': before}
        if before['dataless']:
            info['sha256'] = None
            info['note'] = 'dataless (content in iCloud only); not read, to avoid a download'
        else:
            info['sha256'] = sha256_file(path)
            info['after_this_read'] = stat_info(path)
        june[label] = info
    out['june_files'] = june
    rec.check(S, 'June copy: 73,542,954 bytes, SHA-256 equals the sealed hash and Test_Source_Record, mode 444',
              june['copy']['sha256'] == SEALED_SHA256 == record['sha256']
              and june['copy']['before_this_read']['size'] == SEALED_BYTES == record['bytes']
              and june['copy']['before_this_read']['mode'] == '0o444', june['copy']['sha256'])
    if june['sealed']['sha256'] is None:
        rec.note(S, 'Sealed file not hashed', june['sealed']['note'])
    else:
        rec.check(S, 'Sealed file: SHA-256 equals the download record, mode 444, time stamp 07:59:27 CST kept',
                  june['sealed']['sha256'] == SEALED_SHA256 and june['sealed']['before_this_read']['mode'] == '0o444'
                  and june['sealed']['before_this_read']['mtime_utc'].startswith('2026-11-21T13:59:27'),
                  june['sealed']['sha256'])
    # Access times: what they can and cannot show on this volume (evidence from the checker's two stat snapshots).
    first = {label: snapshot.get(str(path), {}).get('atime_utc') for label, path in
             (('copy', copy_path), ('sealed', sealed_path))}
    unchanged = all(june[k].get('after_this_read', {}).get('atime_utc') == june[k]['before_this_read']['atime_utc']
                    for k in june if june[k]['sha256'])
    analysis = {'pre_check_snapshot_utc': json.loads(snapshot_file.read_text())['snapshot_taken_utc']
                if snapshot_file.exists() else None,
                'june_atime_at_pre_check': first,
                'atime_unchanged_immediately_after_this_checkers_own_read': unchanged}
    after_file = P['out'] / 'stat_snapshot_after_first_run.json'
    if after_file.exists():
        after = json.loads(after_file.read_text())
        lo, hi = utc('2026-11-21T22:18:10+00:00'), utc('2026-11-21T22:18:20+00:00')
        burst = sorted((r['atime_utc'], r['path']) for r in after['files'] if lo <= utc(r['atime_utc']) <= hi)
        by_path = {r['path']: r for r in after['files']}
        may_raw = str(P['root'] / 'taxi' / 'data' / 'raw' / 'yellow_tripdata_2025-05.parquet')
        analysis.update({
            'after_first_check_run_snapshot_utc': after['snapshot_taken_utc'],
            'june_atime_after_first_check_run': {'copy': by_path.get(str(copy_path), {}).get('atime_utc'),
                                                 'sealed': by_path.get(str(sealed_path), {}).get('atime_utc')},
            'files_with_atime_between_22_18_10_and_22_18_20_utc': len(burst),
            'burst_span_utc': [burst[0][0], burst[-1][0]] if burst else None,
            'may_raw_file_in_burst': any(p == may_raw for _, p in burst),
            'burst_files': [{'atime_utc': a, 'path': p} for a, p in burst]})
    out['access_time_analysis'] = analysis
    rec.note(S, 'Access times cannot date or prove the first June access on this volume',
             f'At the checker\'s pre-check snapshot ({analysis["pre_check_snapshot_utc"]}) both June files still '
             f'showed atime {first["copy"]} / {first["sealed"]} (07:59:27 CST, the download), although cp (22:09:03), '
             'record-test-source (22:09:15) and the final run (22:09:31) had read them. Later both showed '
             f'{analysis.get("june_atime_after_first_check_run")}, set in one burst in which '
             f'{analysis.get("files_with_atime_between_22_18_10_and_22_18_20_utc")} files got access times within '
             f'{analysis.get("burst_span_utc")}, among them the May raw file that only the dry runs (22:06-22:07) '
             f'read (in burst: {analysis.get("may_raw_file_in_burst")}), and out of read order (the sealed file, read '
             'first by cp at 22:09:03, got the later stamp). Access times here were applied late and in batches, '
             'stamped with the batch time, so they neither date reads nor show them for several minutes. '
             'What they do show: no read of the sealed file was recorded between the download and the reads still '
             'pending at 22:14 UTC. The order therefore rests on the logs, the run records, the test_data/ birth time, '
             'the sealed file\'s ctime and its dataless state at 22:09:03 UTC.')
    return out, frozen, record


# ---------------------------------------------------------------------------------------------------------------------
# Part 2: recomputation from the saved per-trip predictions
# ---------------------------------------------------------------------------------------------------------------------
def part2(rec, P, np, pd):
    S = 'recompute'
    run = P['plan'] / 'final_run'
    pred = pd.read_parquet(run / 'Test_Predictions.parquet')
    sample = pd.read_parquet(run / 'Test_Sample_2025_06.parquet')
    results = json.loads((run / 'Results.json').read_text())
    n = len(pred)
    y = pred[Y].to_numpy(dtype=float)
    hours = pred['hour'].to_numpy()
    model_columns = list(results['metrics'])
    rec.check(S, 'Test_Predictions.parquet: 25,000 rows, run_mode FINAL, every model in Results.json has a column',
              n == 25000 and set(pred['run_mode']) == {'FINAL'} and all(c in pred.columns for c in model_columns),
              f'{n} rows, {len(model_columns)} prediction columns')
    required = [*MAIN, 'no_month', 'route_hour_of_week_median', 'route_median_weekly_factor',
                'anchor_boosting_leaves31', 'anchor_route_block_weekend_median', 'anchor_no_month', 'zones_only',
                'no_destination', 'no_origin', 'baseline_level', 'cyclical_level', 'weekly_factor',
                *[f'lc_{m}_{a}of{b}_seed{s}' for m in (PRIMARY, COMPARATOR) for a, b in ((1, 4), (1, 2))
                  for s in (441, 442, 443)]]
    rec.check(S, 'Plan Section 8: the prediction file holds every pre-specified per-trip column',
              all(c in pred.columns for c in required), [c for c in required if c not in pred.columns] or None)
    same = all(np.array_equal(pred[c].to_numpy(), sample[c].to_numpy()) for c in
               [PICKUP, DROPOFF, *ROUTE, Y, 'hour', 'weekday', 'month'])
    rec.check(S, 'Prediction rows equal the saved June test sample row for row', same)

    # The test sample itself.
    pick = pred[PICKUP]
    duration = (pred[DROPOFF] - pick).to_numpy().astype('timedelta64[us]').astype('int64') / 6e7
    zones_csv = pd.read_csv(P['root'] / 'taxi' / 'data' / 'raw' / 'taxi_zone_lookup.csv')
    manhattan = set(zones_csv.loc[zones_csv['Borough'].eq('Manhattan'), 'LocationID'].astype(int))
    day_keys = pick.to_numpy().astype('datetime64[D]')
    eligible = (np.allclose(duration, y, rtol=0, atol=1e-9) and bool((y > 0).all()) and bool((y <= 180).all())
                and bool(np.isfinite(y).all()) and bool(pick.dt.year.eq(2025).all()) and bool(pick.dt.month.eq(6).all())
                and bool(pred['PULocationID'].isin(manhattan).all()) and bool(pred['DOLocationID'].isin(manhattan).all())
                and np.array_equal(pred['hour'], pick.dt.hour) and np.array_equal(pred['weekday'], pick.dt.dayofweek)
                and bool(pred['month'].eq(6).all()) and bool(pick.is_monotonic_increasing))
    rec.check(S, 'Test sample meets the eligibility rules (Manhattan zones, June 2025 pickup, 0 < duration <= 180, '
                 'duration = drop-off minus pickup, features consistent, sorted by pickup)', eligible,
              f'{len(manhattan)} Manhattan zone IDs')
    sample_stats = {'rows': n, 'pickup_dates': int(len(np.unique(day_keys))),
                    'pickup_zones': int(pred['PULocationID'].nunique()),
                    'duplicate_trip_keys': int(pred.duplicated(subset=TRIP_KEY).sum()),
                    'routes_unseen_in_primary_training': int((pred['training_route_count'] == 0).sum())}
    problems, counter = [], [0]
    compare_tree('test_sample', sample_stats, results['test_sample'], problems, counter)
    rec.check(S, 'Test sample counts (25,000 trips, 30 dates, 64 zones, 3 duplicated keys, 74 unseen routes)',
              not problems, sample_stats if not problems else problems)

    errors = {m: np.abs(y - pred[m].to_numpy(dtype=float)) for m in model_columns}
    peak = np.isin(hours, PEAK_HOURS)
    metrics = {}
    for m in model_columns:
        e = errors[m]
        metrics[m] = {'n': n, 'mae_minutes': fmean(e), 'p90_absolute_error_minutes': quantiles(e, [0.9])[0],
                      'peak_mae_minutes': fmean(e[peak]), 'offpeak_mae_minutes': fmean(e[~peak]),
                      'mean_signed_error_minutes': fmean(pred[m].to_numpy(dtype=float) - y)}
    problems, counter = [], [0]
    compare_tree('metrics', metrics, results['metrics'], problems, counter)
    rec.check(S, f'MAE, 90th percentile, peak/off-peak MAE and mean signed error of all {len(metrics)} prediction '
                 f'columns equal Results.json ({counter[0]} values)', not problems, problems or None)

    # Clusters and the plan's bootstrap draws (same generator, seed and shape as the plan's script).
    def cluster_weights(keys):
        unique, inverse = np.unique(keys, return_inverse=True)
        k = len(unique)
        draws = np.random.default_rng(SEED).integers(0, k, size=(DRAWS, k))
        weights = np.zeros((DRAWS, k))
        np.add.at(weights, (np.repeat(np.arange(DRAWS), k), draws.ravel()), 1.0)
        return {'inverse': inverse, 'weights': weights, 'k': k}

    day = cluster_weights(day_keys)
    zone = cluster_weights(pred['PULocationID'].to_numpy())

    def cluster_sums(cl, values):
        sums = np.zeros(cl['k'])
        np.add.at(sums, cl['inverse'], values)
        return sums

    def cluster_boot(cl, em, ec):
        counts = cluster_sums(cl, np.ones(n))
        model_sums, comparator_sums = cluster_sums(cl, em), cluster_sums(cl, ec)
        difference = (cl['weights'] @ cluster_sums(cl, em - ec)) / (cl['weights'] @ counts)
        relative = 1.0 - (cl['weights'] @ model_sums) / (cl['weights'] @ comparator_sums)
        better, worse = int((model_sums < comparator_sums).sum()), int((model_sums > comparator_sums).sum())
        return {'clusters': cl['k'], 'draws': DRAWS, 'seed': SEED,
                'difference_ci95_minutes': quantiles(difference, [0.025, 0.975]),
                'relative_reduction_ci95': quantiles(relative, [0.025, 0.975]),
                'clusters_model_better': better, 'clusters_model_worse': worse,
                'sign_test_p_value_two_sided': sign_test_p(better, better + worse) if better + worse else None}

    def trip_boot(em, ec):
        rng = np.random.default_rng(SEED)
        d = em - ec
        diffs, rels, done = [], [], 0
        while done < DRAWS:
            size = min(TRIP_CHUNK, DRAWS - done)
            index = rng.integers(0, n, size=(size, n))
            diffs.append(d[index].sum(axis=1) / n)
            rels.append(1.0 - em[index].sum(axis=1) / ec[index].sum(axis=1))
            done += size
        return {'draws': DRAWS, 'seed': SEED,
                'difference_ci95_minutes': quantiles(np.concatenate(diffs), [0.025, 0.975]),
                'relative_reduction_ci95': quantiles(np.concatenate(rels), [0.025, 0.975])}

    from scipy import stats as sps
    tcrit = t_quantile_upper(0.05, n - 1)
    tcrit_scipy = float(sps.t.ppf(0.975, n - 1))
    rec.check(S, 't critical value (df 24,999): bisection on the incomplete beta equals scipy',
              abs(tcrit - tcrit_scipy) < 1e-9, f'{tcrit:.12f} vs scipy {tcrit_scipy:.12f}')

    def paired(d):
        mean = fmean(d)
        sd = math.sqrt(math.fsum((d - mean) ** 2) / (n - 1))
        se = sd / math.sqrt(n)
        t = mean / se
        p = t_two_sided_p(t, n - 1)
        p_scipy = float(2 * sps.t.sf(abs(t), n - 1))
        return {'n': n, 'mean_difference_minutes': mean, 'ci95_minutes': [mean - tcrit * se, mean + tcrit * se],
                't_statistic': t, 'df': n - 1, 'p_value_two_sided': p, '_p_scipy': p_scipy}

    def compare(m, c, zones=False, trip=False):
        em, ec = errors[m], errors[c]
        out = {'model': m, 'comparator': c, 'mae_model_minutes': fmean(em), 'mae_comparator_minutes': fmean(ec),
               'relative_mae_reduction': 1.0 - fmean(em) / fmean(ec), 'paired_by_trip': paired(em - ec),
               'day_cluster_bootstrap': cluster_boot(day, em, ec)}
        if zones:
            out['pickup_zone_cluster_bootstrap'] = cluster_boot(zone, em, ec)
        if trip:
            out['trip_bootstrap'] = trip_boot(em, ec)
        return out

    specs = [(('primary_comparison',), PRIMARY, COMPARATOR, True, True),
             (('secondary_month_comparison',), PRIMARY, 'no_month', False, False),
             *[(('comparisons_with_primary_model', m), PRIMARY, m, False, False) for m in MAIN[:-1]],
             *[(('exploratory', 'feature_controls', m), PRIMARY, m, False, False)
               for m in ('zones_only', 'no_destination', 'no_origin')],
             (('exploratory', 'anchor_january_april_training', 'booster_vs_baseline'), 'anchor_boosting_leaves31',
              'anchor_route_block_weekend_median', False, False),
             (('exploratory', 'anchor_january_april_training', 'primary_booster_vs_anchor_booster'), PRIMARY,
              'anchor_boosting_leaves31', False, False),
             (('exploratory', 'month_input_january_april_training', 'anchor_booster_vs_anchor_no_month'),
              'anchor_boosting_leaves31', 'anchor_no_month', False, False),
             (('exploratory', 'cyclical_baseline', 'primary_model_vs_cyclical'), PRIMARY, 'route_hour_of_week_median',
              False, False),
             (('exploratory', 'cyclical_baseline', 'cyclical_vs_primary_comparator'), 'route_hour_of_week_median',
              COMPARATOR, False, False),
             (('exploratory', 'pooled_weekly_cycle_baseline', 'primary_model_vs_pooled_weekly'), PRIMARY,
              'route_median_weekly_factor', False, False),
             (('exploratory', 'pooled_weekly_cycle_baseline', 'pooled_weekly_vs_primary_comparator'),
              'route_median_weekly_factor', COMPARATOR, False, False),
             (('exploratory', 'pooled_weekly_cycle_baseline', 'pooled_weekly_vs_route_median'),
              'route_median_weekly_factor', 'route_median', False, False)]
    comparisons = {}
    for keys, m, c, zones, trip in specs:
        mine = compare(m, c, zones, trip)
        comparisons['/'.join(keys)] = mine
        problems, counter = [], [0]
        compare_tree('/'.join(keys), mine, dig(results, keys), problems, counter)
        rec.check(S, f'{"/".join(keys)}: {m} vs {c} ({counter[0]} values: MAE, reduction, t-test, '
                     f'{"day+zone cluster and trip bootstraps" if trip else "day-cluster bootstrap"})',
                  not problems, problems or None)
    primary = comparisons['primary_comparison']
    rec.check(S, 'Paired t p-values: incomplete-beta implementation equals scipy for every comparison',
              all(close_p(v['paired_by_trip']['p_value_two_sided'], v['paired_by_trip']['_p_scipy'])
                  for v in comparisons.values()))

    # Criteria, result statement and month statement, from the rules of plan Sections 6.3 and 7.
    pt = primary['paired_by_trip']
    criteria = {
        'C1_primary_model_mae_at_most_5_minutes': primary['mae_model_minutes'] <= 5.0,
        'C2_relative_mae_reduction_at_least_10_percent': primary['relative_mae_reduction'] >= 0.10,
        'C3_significantly_better_paired_by_trip': pt['p_value_two_sided'] < 0.05 and pt['ci95_minutes'][1] < 0,
        'R1_day_cluster_interval_below_zero': primary['day_cluster_bootstrap']['difference_ci95_minutes'][1] < 0,
        'R2_pickup_zone_cluster_interval_below_zero':
            primary['pickup_zone_cluster_bootstrap']['difference_ci95_minutes'][1] < 0,
        'C2_supplementary_trip_bootstrap_lower_bound_at_least_10_percent':
            primary['trip_bootstrap']['relative_reduction_ci95'][0] >= 0.10}
    rec.check(S, 'Criteria C1, C2, C3, R1, R2 and the stricter C2 reading equal Results.json',
              criteria == results['criteria'], criteria)
    comparator_text = 'the strongest baseline selected on May in development (route + 3-hour block + weekend median)'
    if criteria['C3_significantly_better_paired_by_trip'] and criteria['C1_primary_model_mae_at_most_5_minutes'] \
            and criteria['C2_relative_mae_reduction_at_least_10_percent']:
        expected = ("The proposal's targets were met on held-out June 2025 data, and the improvement over "
                    f"{comparator_text} is statistically significant.")
        if criteria['R1_day_cluster_interval_below_zero'] and criteria['R2_pickup_zone_cluster_interval_below_zero']:
            expected += ' Robust to day and zone clustering: R1 and R2 also hold.'
    else:
        expected = None
    rec.check(S, 'Result statement follows the plan Section 7 table for the recomputed criteria',
              expected is not None and results['result_statement']['statement'] == expected
              and results['result_statement']['outcome'] == 'targets_met_and_significant',
              results['result_statement']['statement'])
    month = comparisons['secondary_month_comparison']
    mp = month['paired_by_trip']
    direction = ('no_significant_difference' if mp['p_value_two_sided'] >= 0.05 else
                 'month_input_helped' if mp['mean_difference_minutes'] < 0 else 'month_input_hurt')
    mday = month['day_cluster_bootstrap']['difference_ci95_minutes']
    reading = results['secondary_month_comparison']['reading']
    rec.check(S, 'Month comparison reading follows plan Section 6.3 (p >= 0.05: no significant difference; day '
                 'interval includes zero)',
              reading['direction'] == direction and reading['significant_by_trip'] is (mp['p_value_two_sided'] < 0.05)
              and reading['day_cluster_interval_excludes_zero'] is (mday[1] < 0 or mday[0] > 0),
              {'direction': direction, 'p': mp['p_value_two_sided'], 'statement': reading['statement']})

    # 21 pairwise trip-level t-tests with Holm (plan Section 6.4).
    pair_tests = {}
    for i, a in enumerate(MAIN):
        for b in MAIN[i + 1:]:
            pair_tests[(a, b)] = paired(errors[a] - errors[b])
    adjusted = holm({k: v['p_value_two_sided'] for k, v in pair_tests.items()})
    pairwise = []
    for (a, b), v in pair_tests.items():
        better = (a if v['mean_difference_minutes'] < 0 else b) if adjusted[(a, b)] < 0.05 else None
        pairwise.append({'model_a': a, 'model_b': b, 'mean_difference_a_minus_b_minutes': v['mean_difference_minutes'],
                         'ci95_minutes': v['ci95_minutes'], 'p_value_two_sided': v['p_value_two_sided'],
                         'holm_adjusted_p_value': adjusted[(a, b)], 'significantly_better': better})
    problems, counter = [], [0]
    compare_tree('pairwise_paired_t_tests_holm', pairwise, results['pairwise_paired_t_tests_holm'], problems, counter)
    significant = sum(row['significantly_better'] is not None for row in pairwise)
    rec.check(S, f'21 pairwise trip-level t-tests with Holm equal Results.json ({counter[0]} values; '
                 f'{significant} of 21 significant)', not problems, problems or None)

    # Table 2 robustness family (plan Section 6.4).
    counts_day = cluster_sums(day, np.ones(n))
    daily = {m: cluster_sums(day, errors[m]) / counts_day for m in MAIN}
    table2 = []
    for i, a in enumerate(MAIN):
        for b in MAIN[i + 1:]:
            boot = (day['weights'] @ cluster_sums(day, errors[a] - errors[b])) / (day['weights'] @ counts_day)
            tail = min(int((boot <= 0).sum()), int((boot >= 0).sum()))
            a_lower, b_lower = int((daily[a] < daily[b]).sum()), int((daily[b] < daily[a]).sum())
            table2.append({'model_a': a, 'model_b': b,
                           'mean_difference_a_minus_b_minutes': fmean(errors[a] - errors[b]),
                           'day_bootstrap_ci95_minutes': quantiles(boot, [0.025, 0.975]),
                           'bootstrap_p_value_two_sided': min(1.0, 2 * (tail + 1) / (DRAWS + 1)),
                           'dates': day['k'], 'dates_a_lower': a_lower, 'dates_b_lower': b_lower,
                           'sign_test_p_value_two_sided': sign_test_p(a_lower, a_lower + b_lower)
                           if a_lower + b_lower else 1.0})
    boot_holm = holm({(r['model_a'], r['model_b']): r['bootstrap_p_value_two_sided'] for r in table2})
    sign_holm = holm({(r['model_a'], r['model_b']): r['sign_test_p_value_two_sided'] for r in table2})
    for row in table2:
        key = (row['model_a'], row['model_b'])
        row.update({'bootstrap_p_holm': boot_holm[key], 'sign_test_p_holm': sign_holm[key],
                    'significant_bootstrap_holm': boot_holm[key] < 0.05,
                    'significant_sign_test_holm': sign_holm[key] < 0.05})
        row['significantly_better'] = ((row['model_a'] if row['mean_difference_a_minus_b_minutes'] < 0
                                        else row['model_b']) if row['significant_bootstrap_holm'] else None)
    problems, counter = [], [0]
    compare_tree('pairwise_table2_method_robustness.pairs', table2,
                 results['pairwise_table2_method_robustness']['pairs'], problems, counter)
    differ = [[r['model_a'], r['model_b']] for r, s in zip(table2, pairwise)
              if r['significantly_better'] != s['significantly_better']]
    rec.check(S, f'Table 2 robustness family (date bootstrap p, sign tests, Holm) equals Results.json '
                 f'({counter[0]} values); pairs whose verdict differs: {differ or "none"}',
              not problems and differ == results['pairwise_table2_method_robustness'][
                  'pairs_where_verdict_differs_from_trip_level_family'], problems or None)

    # Learning curve (descriptive).
    lc_rows = []
    for a, b in ((1, 4), (1, 2)):
        fits = [(s, fmean(errors[f'lc_{PRIMARY}_{a}of{b}_seed{s}']), fmean(errors[f'lc_{COMPARATOR}_{a}of{b}_seed{s}']))
                for s in (441, 442, 443)]
        lc_rows.append({'fraction': f'{a}/{b}', 'primary_model_mae_mean': fmean([f[1] for f in fits]),
                        'primary_model_mae_min': min(f[1] for f in fits),
                        'primary_model_mae_max': max(f[1] for f in fits),
                        'comparator_mae_mean': fmean([f[2] for f in fits]),
                        'comparator_mae_min': min(f[2] for f in fits), 'comparator_mae_max': max(f[2] for f in fits),
                        'mean_difference_minutes': fmean([f[1] - f[2] for f in fits])})
    lc_rows.append({'fraction': '1/1', 'primary_model_mae_mean': metrics[PRIMARY]['mae_minutes'],
                    'comparator_mae_mean': metrics[COMPARATOR]['mae_minutes'],
                    'mean_difference_minutes': metrics[PRIMARY]['mae_minutes'] - metrics[COMPARATOR]['mae_minutes']})
    problems, counter = [], [0]
    compare_tree('exploratory.learning_curve.rows', lc_rows, results['exploratory']['learning_curve']['rows'],
                 problems, counter)
    rec.check(S, f'Learning-curve means, minima, maxima and differences equal Results.json ({counter[0]} values)',
              not problems, problems or None)

    # Structure checks that need only the prediction file.
    levels = pred['baseline_level'].value_counts().to_dict()
    cyc_levels = pred['cyclical_level'].value_counts().to_dict()
    outside = pred['cyclical_level'].to_numpy() != 'route_hour_of_week'
    rec.check(S, 'Comparator back-off counts and cyclical level counts equal Results.json',
              levels == results['baseline_fallback_counts'][COMPARATOR]
              and cyc_levels == results['exploratory']['cyclical_baseline']['fallback_counts'],
              {'comparator': levels, 'cyclical': cyc_levels})
    rec.check(S, 'Cyclical baseline equals the comparator wherever its hour-of-week level is not used',
              np.array_equal(pred['route_hour_of_week_median'].to_numpy()[outside],
                             pred[COMPARATOR].to_numpy()[outside]))
    factors = results['exploratory']['pooled_weekly_cycle_baseline']['factor_estimation']['factor_by_hour_of_week']
    how = (pred['weekday'] * 24 + pred['hour']).to_numpy()
    rec.check(S, 'Pooled baseline = route median x weekly factor; each trip\'s factor is its hour-of-week factor',
              np.array_equal(pred['route_median_weekly_factor'].to_numpy(),
                             pred['route_median'].to_numpy() * pred['weekly_factor'].to_numpy())
              and np.array_equal(pred['weekly_factor'].to_numpy(), np.asarray(factors)[how]))

    # Group metrics (descriptive breakdowns of plan Sections 5 and 6.5).
    group_csv = pd.read_csv(run / 'Group_Metrics.csv', dtype={'group': str})
    support = pred['training_route_count'].to_numpy()
    labels = np.select([support >= 20, support >= 5, support >= 1], ['20+', '5-19', '1-4'], default='unseen')
    dimensions = {'hour': hours.astype(str), 'weekday': pred['weekday'].to_numpy().astype(str),
                  'period': np.where(peak, 'peak', 'off-peak'), 'route_support': labels}
    group_models = [*MAIN, 'no_month', 'route_hour_of_week_median', 'route_median_weekly_factor']
    mine_groups = {}
    for dim, lab in dimensions.items():
        for g in sorted(set(lab)):
            mask = lab == g
            for m in group_models:
                mine_groups[(dim, g, m)] = (int(mask.sum()), fmean(errors[m][mask]))
    theirs_groups = {(r.dimension, str(r.group), r.model): (int(r.n), float(r.mae_minutes))
                     for r in group_csv.itertuples()}
    bad = [k for k in mine_groups if k not in theirs_groups or theirs_groups[k][0] != mine_groups[k][0]
           or abs(theirs_groups[k][1] - mine_groups[k][1]) > 1e-9]
    rec.check(S, f'Group_Metrics.csv: all {len(mine_groups)} rows (hour, weekday, period, route support x 10 models) '
                 'equal the recomputed n and MAE', not bad and len(theirs_groups) == len(mine_groups),
              bad[:5] or None)
    rec.note(S, 'Group breakdowns cover the 7 main models, no-month and the two cyclical baselines (plan 6.5)',
             'the three anchor models have MAE, p90, peak/off-peak and mean signed error in Results.json but no '
             'hour/weekday/route-support rows; plan Section 5 says they are "scored with the same metrics", '
             'Section 6.5 lists the breakdown models without them')

    values = {'metrics': metrics, 'comparisons': comparisons, 'criteria': criteria, 'pairwise': pairwise,
              'table2': table2, 'learning_curve': lc_rows, 'test_sample': sample_stats,
              'tcrit': tcrit, 'tcrit_scipy': tcrit_scipy, 'results': results}
    return values, pred, sample


# ---------------------------------------------------------------------------------------------------------------------
# Part 3: reproduction of the stored predictions with the frozen settings (no new analysis)
# ---------------------------------------------------------------------------------------------------------------------
def part3(rec, P, np, pd, pred, sample, results):
    S = 'reproduction'
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder
    from threadpoolctl import threadpool_limits
    taxi = P['root'] / 'taxi'
    for relative, expected in RECORDED_INPUTS.items():
        info = stat_info(taxi / relative)
        if info['dataless']:
            rec.note(S, 'Skipped', f'{relative} is an iCloud placeholder; not read, to avoid a download')
            return None
        if sha256_file(taxi / relative) != expected:
            rec.check(S, f'{relative} matches the SHA-256 recorded in the frozen script', False)
            return None
    rec.check(S, 'The five development samples and the zone lookup match the SHA-256 recorded in the frozen script',
              True)
    samples = {m: pd.read_parquet(taxi / f'development/sample_2025_{m:02d}.parquet') for m in range(1, 6)}

    def time_groups(frame):
        return frame.assign(hour_block=frame['hour'] // 3, weekend=(frame['weekday'] >= 5).astype(int),
                            hour_of_week=frame['weekday'] * 24 + frame['hour'])

    def build(months):
        candidates = pd.concat([samples[m] for m in months], ignore_index=True)
        keep = (candidates[DROPOFF] < pd.Timestamp(2025, 6, 1)).to_numpy()
        return time_groups(candidates.loc[keep].reset_index(drop=True)), len(candidates), int((~keep).sum())

    primary, primary_candidates, primary_purged = build([1, 2, 3, 4, 5])
    anchor, anchor_candidates, anchor_purged = build([1, 2, 3, 4])
    test = time_groups(sample.copy())
    by_month = primary['month'].value_counts().sort_index().to_dict()
    lc_sizes = {f'{a}/{b}': int(sum(v * a // b for v in by_month.values())) for a, b in ((1, 4), (1, 2))}
    rec.check(S, 'Training sets: primary 124,989 rows (11 May trips removed by the cutoff), anchor 100,000 (0 removed); '
                 'learning-curve subset sizes 31,247 and 62,494',
              (len(primary), primary_purged, len(anchor), anchor_purged) == (124989, 11, 100000, 0)
              and lc_sizes == {'1/4': 31247, '1/2': 62494}, {'by_month': by_month, 'lc': lc_sizes})
    key_overlap = len(test[TRIP_KEY].merge(primary[TRIP_KEY].drop_duplicates(), on=TRIP_KEY, how='inner'))
    rec.check(S, 'Leakage: no test trip key occurs in training; training drop-offs before June; test pickups in June',
              key_overlap == 0 and bool((primary[DROPOFF] < pd.Timestamp(2025, 6, 1)).all())
              and bool((test[PICKUP] >= pd.Timestamp(2025, 6, 1)).all())
              and bool((test[PICKUP] < pd.Timestamp(2025, 7, 1)).all()), f'{key_overlap} overlapping keys')

    def chain(train, target, levels, global_median):
        values = np.full(len(target), np.nan)
        level = np.full(len(target), 'global', dtype=object)
        support = np.zeros(len(target), dtype=int)
        for label, keys, minimum in levels:
            stats = train.groupby(keys)[Y].agg(med='median', cnt='size').reset_index()
            matched = target[keys].merge(stats, on=keys, how='left')
            use = np.isnan(values) & (matched['cnt'].fillna(0).to_numpy() >= minimum)
            values[use] = matched['med'].to_numpy()[use]
            level[use] = label
            support[use] = matched['cnt'].to_numpy()[use]
        values[np.isnan(values)] = global_median
        return values, level, support

    route_levels = [('route', ROUTE, 5)]
    comparator_levels = [('route_block_weekend', [*ROUTE, 'hour_block', 'weekend'], 10),
                         ('route_block', [*ROUTE, 'hour_block'], 10), ('route', ROUTE, 5)]
    refit, extra = {}, {}
    g = float(primary[Y].median())
    refit['global_median'] = np.full(len(test), g)
    refit['route_median'], _, _ = chain(primary, test, route_levels, g)
    refit['route_hour_median'], _, _ = chain(primary, test, [('route_hour', [*ROUTE, 'hour'], 5), *route_levels], g)
    refit[COMPARATOR], comparator_level, comparator_support = chain(primary, test, comparator_levels, g)
    refit['route_hour_of_week_median'], cyc_level, cyc_support = chain(
        primary, test, [('route_hour_of_week', [*ROUTE, 'hour_of_week'], 10), *comparator_levels], g)
    ga = float(anchor[Y].median())
    refit['anchor_route_block_weekend_median'], _, _ = chain(anchor, test, comparator_levels, ga)

    # Pooled weekly cycle: factor per hour of week from training rows only.
    train_base, _, _ = chain(primary, primary, route_levels, g)
    ratio = pd.DataFrame({'how': primary['hour_of_week'].to_numpy(), 'r': primary[Y].to_numpy() / train_base})
    slot = ratio.groupby('how')['r'].agg(['median', 'size']).reindex(range(168))
    slot_counts = slot['size'].fillna(0).astype(int).to_numpy()
    factor = np.where(slot_counts >= 10, slot['median'].to_numpy(), 1.0)
    base_test, base_level, _ = chain(primary, test, route_levels, g)
    trip_factor = factor[test['hour_of_week'].to_numpy()]
    refit['route_median_weekly_factor'] = base_test * trip_factor
    stored_factors = np.asarray(
        results['exploratory']['pooled_weekly_cycle_baseline']['factor_estimation']['factor_by_hour_of_week'])
    extra['weekly_factor'] = {'slots_with_factor': int((slot_counts >= 10).sum()), 'min_trips': int(slot_counts.min()),
                              'median_trips': float(np.median(slot_counts)), 'max_trips': int(slot_counts.max()),
                              'factor_min': float(factor.min()), 'factor_max': float(factor.max()),
                              'training_rows': int(len(primary)),
                              'max_abs_factor_difference_vs_results': float(np.max(np.abs(factor - stored_factors)))}
    rec.check(S, 'Pooled weekly factors recomputed from training rows: 168 of 168 slots, fewest 23 trips, median 830.5, '
                 'most 1,657, range 0.608-1.241, equal to Results.json and to each trip\'s stored factor',
              extra['weekly_factor']['max_abs_factor_difference_vs_results'] == 0.0
              and np.array_equal(trip_factor, pred['weekly_factor'].to_numpy())
              and (extra['weekly_factor']['slots_with_factor'], extra['weekly_factor']['min_trips'],
                   extra['weekly_factor']['median_trips'], extra['weekly_factor']['max_trips']) == (168, 23, 830.5, 1657)
              and f"{factor.min():.3f}-{factor.max():.3f}" == '0.608-1.241', extra['weekly_factor'])

    def booster(features, leaves=31):
        return HistGradientBoostingRegressor(loss='absolute_error', max_leaf_nodes=leaves, max_iter=250,
                                             learning_rate=0.1, early_stopping=False, random_state=441,
                                             categorical_features=[f in ROUTE for f in features])

    def fit(model, train, features, target=test):
        with threadpool_limits(limits=2):
            model.fit(train[features], train[Y])
            return np.maximum(model.predict(target[features]), 0), model

    no_month = ['PULocationID', 'DOLocationID', 'hour', 'weekday']
    started = time.perf_counter()
    refit['ridge'], _ = fit(make_pipeline(OneHotEncoder(handle_unknown='ignore'), Ridge(alpha=1, solver='lsqr')),
                            primary, FEATURES)
    refit['boosting_leaves15'], _ = fit(booster(FEATURES, 15), primary, FEATURES)
    refit[PRIMARY], primary_model = fit(booster(FEATURES), primary, FEATURES)
    refit['no_month'], _ = fit(booster(no_month), primary, no_month)
    refit['anchor_boosting_leaves31'], _ = fit(booster(FEATURES), anchor, FEATURES)
    refit['anchor_no_month'], _ = fit(booster(no_month), anchor, no_month)
    altered = test[FEATURES].copy()
    altered['month'] = 5
    with threadpool_limits(limits=2):
        as_may = np.maximum(primary_model.predict(altered), 0)
    extra['fit_seconds'] = time.perf_counter() - started
    differences = {m: float(np.max(np.abs(v - pred[m].to_numpy(dtype=float)))) for m, v in refit.items()}
    extra['max_abs_difference_vs_stored_predictions'] = differences
    rec.check(S, f'Refitted {len(refit)} models with the frozen settings reproduce the stored June predictions exactly '
                 f'(max abs differences in minutes)', all(v == 0.0 for v in differences.values()), differences)
    rec.check(S, 'Comparator and cyclical back-off levels and supports, base levels of the pooled baseline and the '
                 'training route counts equal the stored columns and Results.json',
              np.array_equal(comparator_level, pred['baseline_level'].to_numpy())
              and np.array_equal(comparator_support, pred['baseline_training_support'].to_numpy())
              and np.array_equal(cyc_level, pred['cyclical_level'].to_numpy())
              and np.array_equal(cyc_support, pred['cyclical_training_support'].to_numpy())
              and pd.Series(base_level).value_counts().to_dict()
              == results['exploratory']['pooled_weekly_cycle_baseline']['factor_estimation']['base_levels_in_test']
              and np.array_equal(test[ROUTE].merge(primary.groupby(ROUTE).size().rename('c').reset_index(), on=ROUTE,
                                                   how='left')['c'].fillna(0).astype(int).to_numpy(),
                                 pred['training_route_count'].to_numpy()))
    change = float(np.max(np.abs(as_may - refit[PRIMARY])))
    extra['month_diagnostic_max_abs_change'] = change
    rec.check(S, 'Month diagnostic: month 6 replaced by 5 leaves every primary prediction unchanged', change == 0.0
              and results['exploratory']['month_feature_diagnostic'][
                  'max_abs_change_when_month_set_to_latest_training_month'] == 0.0, change)
    routes = primary.groupby(ROUTE).size()
    cells = primary.groupby([*ROUTE, 'hour_of_week']).size()
    extra['training_structure'] = {'distinct_routes': int(len(routes)), 'median_trips_per_route': float(routes.median()),
                                   'max_trips_per_route': int(routes.max()), 'route_how_cells': int(len(cells)),
                                   'cells_with_10_plus': int((cells >= 10).sum()),
                                   'trips_in_cells_with_10_plus': int(cells[cells >= 10].sum())}
    rec.check(S, 'Plan Section 4 training-structure numbers (3,510 routes, median 15, busiest 1,051; 157 of 83,884 '
                 'route x hour-of-week cells with >= 10 trips holding 1,954 trips)',
              extra['training_structure'] == {'distinct_routes': 3510, 'median_trips_per_route': 15.0,
                                              'max_trips_per_route': 1051, 'route_how_cells': 83884,
                                              'cells_with_10_plus': 157, 'trips_in_cells_with_10_plus': 1954},
              extra['training_structure'])
    return extra


# ---------------------------------------------------------------------------------------------------------------------
# May dry run (development numbers quoted in the plan and the run summary)
# ---------------------------------------------------------------------------------------------------------------------
def may_numbers(P, np, pd):
    frame = pd.read_parquet(P['plan'] / 'dry_run_2026-11-21_v3' / 'DRY_RUN_Test_Predictions.parquet')
    y = frame[Y].to_numpy(dtype=float)
    out = {}
    for m in (PRIMARY, COMPARATOR, 'route_median_weekly_factor'):
        p = frame[m].to_numpy(dtype=float)
        out[m] = {'mae': fmean(np.abs(y - p)), 'mse': fmean(p - y)}
    out['reduction_vs_comparator'] = 1 - out[PRIMARY]['mae'] / out[COMPARATOR]['mae']
    out['reduction_vs_pooled'] = 1 - out[PRIMARY]['mae'] / out['route_median_weekly_factor']['mae']
    out['rows'] = len(frame)
    out['months'] = sorted(set(int(v) for v in frame['month']))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Summary.md lines and run-summary claims
# ---------------------------------------------------------------------------------------------------------------------
def f3(x):
    return f'{x:.3f}'.replace('-', '−')


def iv(v):
    return f'[{f3(v[0])}, {f3(v[1])}]'


def pct(x):
    return f'{100 * x:.1f}%'.replace('-', '−')


def ptxt(p):
    if p is None:
        return 'n/a'
    if p < 1e-16:
        return '< 1e-16'
    return f'{p:.1e}' if p < 0.001 else f'{p:.3f}'


def summary_lines(V, refit_extra):
    m, C = V['metrics'], V['comparisons']
    lines = []
    for name in MAIN:
        row = m[name]
        if name == PRIMARY:
            trip = day = 'reference'
        else:
            c = C[f'comparisons_with_primary_model/{name}']
            trip = f"{f3(c['paired_by_trip']['mean_difference_minutes'])} {iv(c['paired_by_trip']['ci95_minutes'])}"
            day = iv(c['day_cluster_bootstrap']['difference_ci95_minutes'])
        lines.append(f"| {DISPLAY[name]} | {f3(row['mae_minutes'])} | {f3(row['p90_absolute_error_minutes'])} | "
                     f"{f3(row['peak_mae_minutes'])} | {f3(row['offpeak_mae_minutes'])} | "
                     f"{f3(row['mean_signed_error_minutes'])} | {trip} | {day} |")
    p = C['primary_comparison']
    pt = p['paired_by_trip']
    lines += [f"- MAE {f3(p['mae_model_minutes'])} versus {f3(p['mae_comparator_minutes'])} minutes; relative reduction "
              f"{pct(p['relative_mae_reduction'])}.",
              f"- Paired by trip (primary test): mean difference {f3(pt['mean_difference_minutes'])} minutes, 95% "
              f"t-interval {iv(pt['ci95_minutes'])}, two-sided p {ptxt(pt['p_value_two_sided'])} (n = {pt['n']:,}).",
              f"- Trip bootstrap ({DRAWS:,} draws): difference {iv(p['trip_bootstrap']['difference_ci95_minutes'])}; "
              f"relative reduction [{pct(p['trip_bootstrap']['relative_reduction_ci95'][0])}, "
              f"{pct(p['trip_bootstrap']['relative_reduction_ci95'][1])}]."]
    for key, title in (('day_cluster_bootstrap', 'pickup dates (R1)'), ('pickup_zone_cluster_bootstrap',
                                                                        'pickup zones (R2)')):
        b = p[key]
        lines.append(f"- Clustered by {title}, {b['clusters']} clusters: difference {iv(b['difference_ci95_minutes'])}; "
                     f"relative reduction [{pct(b['relative_reduction_ci95'][0])}, {pct(b['relative_reduction_ci95'][1])}]; "
                     f"boosting has the lower error in {b['clusters_model_better']} of {b['clusters']} clusters and the "
                     f"higher error in {b['clusters_model_worse']} (two-sided sign test p "
                     f"{ptxt(b['sign_test_p_value_two_sided'])}).")
    pooled = C['exploratory/pooled_weekly_cycle_baseline/primary_model_vs_pooled_weekly']
    lines.append(f"the primary model's relative MAE reduction is {pct(pooled['relative_mae_reduction'])} (MAE "
                 f"{f3(pooled['mae_model_minutes'])} versus {f3(pooled['mae_comparator_minutes'])} minutes; difference "
                 f"{f3(pooled['paired_by_trip']['mean_difference_minutes'])}, 95% t-interval "
                 f"{iv(pooled['paired_by_trip']['ci95_minutes'])}, day-cluster interval "
                 f"{iv(pooled['day_cluster_bootstrap']['difference_ci95_minutes'])}).")
    s = C['secondary_month_comparison']
    sday = s['day_cluster_bootstrap']['difference_ci95_minutes']
    lines += [f"- Boosting, 31 leaves (with month) versus Boosting, without month, both fitted on the primary training "
              f"set: MAE {f3(s['mae_model_minutes'])} versus {f3(s['mae_comparator_minutes'])} minutes.",
              f"- Paired by trip: mean difference (with month minus without) {f3(s['paired_by_trip']['mean_difference_minutes'])} "
              f"minutes, 95% t-interval {iv(s['paired_by_trip']['ci95_minutes'])}, two-sided p "
              f"{ptxt(s['paired_by_trip']['p_value_two_sided'])}.",
              f"- Clustered by pickup dates: {iv(sday)} ({'excludes' if (sday[1] < 0 or sday[0] > 0) else 'includes'} zero)."]
    for row in V['pairwise']:
        lines.append(f"| {DISPLAY[row['model_a']]} | {DISPLAY[row['model_b']]} | "
                     f"{f3(row['mean_difference_a_minus_b_minutes'])} | {iv(row['ci95_minutes'])} | "
                     f"{ptxt(row['holm_adjusted_p_value'])} | "
                     f"{DISPLAY[row['significantly_better']] if row['significantly_better'] else 'neither'} |")
    for row in V['table2']:
        lines.append(f"| {DISPLAY[row['model_a']]} | {DISPLAY[row['model_b']]} | "
                     f"{f3(row['mean_difference_a_minus_b_minutes'])} | {iv(row['day_bootstrap_ci95_minutes'])} | "
                     f"{ptxt(row['bootstrap_p_holm'])} | {row['dates_a_lower']} / {row['dates_b_lower']} of "
                     f"{row['dates']} | {ptxt(row['sign_test_p_holm'])} | "
                     f"{DISPLAY[row['significantly_better']] if row['significantly_better'] else 'neither'} |")
    for name in ('no_month', 'route_hour_of_week_median', 'route_median_weekly_factor', 'anchor_boosting_leaves31',
                 'anchor_route_block_weekend_median', 'anchor_no_month'):
        row = m[name]
        lines.append(f"| {DISPLAY[name]} | {f3(row['mae_minutes'])} | {f3(row['p90_absolute_error_minutes'])} | "
                     f"{f3(row['peak_mae_minutes'])} | {f3(row['offpeak_mae_minutes'])} | "
                     f"{f3(row['mean_signed_error_minutes'])} |")
    exploratory = [(f'Full boosting minus {DISPLAY[k]}', f'exploratory/feature_controls/{k}')
                   for k in ('zones_only', 'no_destination', 'no_origin')]
    exploratory += [
        ('January-April boosting minus January-April baseline', 'exploratory/anchor_january_april_training/booster_vs_baseline'),
        ('Primary boosting minus January-April boosting',
         'exploratory/anchor_january_april_training/primary_booster_vs_anchor_booster'),
        ("January-April boosting (with month) minus January-April boosting without month (F1, reviewer's setting)",
         'exploratory/month_input_january_april_training/anchor_booster_vs_anchor_no_month'),
        (f"Full boosting minus {DISPLAY['route_hour_of_week_median']}", 'exploratory/cyclical_baseline/primary_model_vs_cyclical'),
        (f"{DISPLAY['route_hour_of_week_median']} minus {DISPLAY[COMPARATOR]}",
         'exploratory/cyclical_baseline/cyclical_vs_primary_comparator'),
        (f"Full boosting minus {DISPLAY['route_median_weekly_factor']}",
         'exploratory/pooled_weekly_cycle_baseline/primary_model_vs_pooled_weekly'),
        (f"{DISPLAY['route_median_weekly_factor']} minus {DISPLAY[COMPARATOR]}",
         'exploratory/pooled_weekly_cycle_baseline/pooled_weekly_vs_primary_comparator'),
        (f"{DISPLAY['route_median_weekly_factor']} minus {DISPLAY['route_median']}",
         'exploratory/pooled_weekly_cycle_baseline/pooled_weekly_vs_route_median')]
    for title, key in exploratory:
        c = C[key]
        lines.append(f"| {title} | {f3(c['mae_model_minutes'])} | {f3(c['mae_comparator_minutes'])} | "
                     f"{f3(c['paired_by_trip']['mean_difference_minutes'])} {iv(c['paired_by_trip']['ci95_minutes'])} | "
                     f"{iv(c['day_cluster_bootstrap']['difference_ci95_minutes'])} |")
    sizes = {'1/4': 31247, '1/2': 62494, '1/1': 124989}
    for row in V['learning_curve']:
        if row['fraction'] == '1/1':
            lo_m = hi_m = row['primary_model_mae_mean']
            lo_c = hi_c = row['comparator_mae_mean']
        else:
            lo_m, hi_m = row['primary_model_mae_min'], row['primary_model_mae_max']
            lo_c, hi_c = row['comparator_mae_min'], row['comparator_mae_max']
        lines.append(f"| {row['fraction']} | {sizes[row['fraction']]:,} | {f3(row['primary_model_mae_mean'])} "
                     f"[{f3(lo_m)}, {f3(hi_m)}] | {f3(row['comparator_mae_mean'])} [{f3(lo_c)}, {f3(hi_c)}] | "
                     f"{f3(row['mean_difference_minutes'])} |")
    return lines


def claims(V, may, refit_extra):
    """(label, number as printed in the run summary, recomputed value, format)."""
    m, C = V['metrics'], V['comparisons']
    p = C['primary_comparison']
    pt = p['paired_by_trip']
    out = [('test trips', '25000', V['test_sample']['rows'], 'int'),
           ('test pickup dates', '30', V['test_sample']['pickup_dates'], 'int'),
           ('boosting-31 MAE', '3.324', m[PRIMARY]['mae_minutes'], 'f3'),
           ('boosting-31 MAE (6 d.p.)', '3.324228', m[PRIMARY]['mae_minutes'], 'f6'),
           ('comparator MAE', '3.868', m[COMPARATOR]['mae_minutes'], 'f3'),
           ('comparator MAE (6 d.p.)', '3.867655', m[COMPARATOR]['mae_minutes'], 'f6'),
           ('relative reduction', '14.1%', p['relative_mae_reduction'], 'pct'),
           ('relative reduction (5 d.p.)', '0.14051', p['relative_mae_reduction'], 'f5'),
           ('paired mean difference', '-0.543', pt['mean_difference_minutes'], 'f3'),
           ('paired mean difference (5 d.p.)', '-0.54343', pt['mean_difference_minutes'], 'f5'),
           ('t-interval low', '-0.574', pt['ci95_minutes'][0], 'f3'),
           ('t-interval high', '-0.513', pt['ci95_minutes'][1], 'f3'),
           ('t statistic', '-34.92', pt['t_statistic'], 'f2'),
           ('df', '24999', pt['df'], 'int'),
           ('two-sided p', '7.3e-261', pt['p_value_two_sided'], 'e1'),
           ('trip bootstrap difference low', '-0.574', p['trip_bootstrap']['difference_ci95_minutes'][0], 'f3'),
           ('trip bootstrap difference high', '-0.513', p['trip_bootstrap']['difference_ci95_minutes'][1], 'f3'),
           ('trip bootstrap reduction low', '13.4%', p['trip_bootstrap']['relative_reduction_ci95'][0], 'pct'),
           ('trip bootstrap reduction high', '14.8%', p['trip_bootstrap']['relative_reduction_ci95'][1], 'pct'),
           ('R1 day interval low', '-0.592', p['day_cluster_bootstrap']['difference_ci95_minutes'][0], 'f3'),
           ('R1 day interval high', '-0.498', p['day_cluster_bootstrap']['difference_ci95_minutes'][1], 'f3'),
           ('R1 days boosting better', '30', p['day_cluster_bootstrap']['clusters_model_better'], 'int'),
           ('R1 days', '30', p['day_cluster_bootstrap']['clusters'], 'int'),
           ('R1 sign test p', '1.9e-09', p['day_cluster_bootstrap']['sign_test_p_value_two_sided'], 'e1'),
           ('R2 zone interval low', '-0.645', p['pickup_zone_cluster_bootstrap']['difference_ci95_minutes'][0], 'f3'),
           ('R2 zone interval high', '-0.465', p['pickup_zone_cluster_bootstrap']['difference_ci95_minutes'][1], 'f3'),
           ('R2 zones boosting better', '63', p['pickup_zone_cluster_bootstrap']['clusters_model_better'], 'int'),
           ('R2 zones', '64', p['pickup_zone_cluster_bootstrap']['clusters'], 'int'),
           ('R2 sign test p', '< 1e-16', p['pickup_zone_cluster_bootstrap']['sign_test_p_value_two_sided'], 'ptxt')]
    pooled = C['exploratory/pooled_weekly_cycle_baseline/primary_model_vs_pooled_weekly']
    out += [('pooled baseline MAE', '3.601', m['route_median_weekly_factor']['mae_minutes'], 'f3'),
            ('reduction vs pooled baseline', '7.7%', pooled['relative_mae_reduction'], 'pct'),
            ('boosting minus pooled', '-0.277', pooled['paired_by_trip']['mean_difference_minutes'], 'f3'),
            ('boosting minus pooled t low', '-0.304', pooled['paired_by_trip']['ci95_minutes'][0], 'f3'),
            ('boosting minus pooled t high', '-0.250', pooled['paired_by_trip']['ci95_minutes'][1], 'f3'),
            ('boosting minus pooled day low', '-0.324', pooled['day_cluster_bootstrap']['difference_ci95_minutes'][0], 'f3'),
            ('boosting minus pooled day high', '-0.232', pooled['day_cluster_bootstrap']['difference_ci95_minutes'][1], 'f3')]
    s = C['secondary_month_comparison']
    out += [('month: with month MAE', '3.324', s['mae_model_minutes'], 'f3'),
            ('month: without month MAE', '3.320', s['mae_comparator_minutes'], 'f3'),
            ('month: difference', '0.004', s['paired_by_trip']['mean_difference_minutes'], 'f3'),
            ('month: t low', '-0.009', s['paired_by_trip']['ci95_minutes'][0], 'f3'),
            ('month: t high', '0.017', s['paired_by_trip']['ci95_minutes'][1], 'f3'),
            ('month: p', '0.559', s['paired_by_trip']['p_value_two_sided'], 'ptxt'),
            ('month: day low', '-0.021', s['day_cluster_bootstrap']['difference_ci95_minutes'][0], 'f3'),
            ('month: day high', '0.028', s['day_cluster_bootstrap']['difference_ci95_minutes'][1], 'f3')]
    for name, mae in zip(MAIN, ('6.076', '3.934', '3.930', '3.868', '5.734', '3.435', '3.324')):
        out.append((f'{name} MAE', mae, m[name]['mae_minutes'], 'f3'))
    for name, d, lo, hi in (('global_median', '-2.752', '-2.819', '-2.681'), ('route_median', '-0.610', '-0.672', '-0.551'),
                            ('route_hour_median', '-0.606', '-0.660', '-0.553'),
                            ('route_block_weekend_median', '-0.543', '-0.592', '-0.498'),
                            ('ridge', '-2.409', '-2.466', '-2.351'), ('boosting_leaves15', '-0.111', '-0.129', '-0.093')):
        c = C[f'comparisons_with_primary_model/{name}']
        out += [(f'boosting-31 minus {name}', d, c['paired_by_trip']['mean_difference_minutes'], 'f3'),
                (f'boosting-31 minus {name} day low', lo, c['day_cluster_bootstrap']['difference_ci95_minutes'][0], 'f3'),
                (f'boosting-31 minus {name} day high', hi, c['day_cluster_bootstrap']['difference_ci95_minutes'][1], 'f3')]
    out += [('boosting-31 p90', '6.800', m[PRIMARY]['p90_absolute_error_minutes'], 'f3'),
            ('comparator p90', '8.267', m[COMPARATOR]['p90_absolute_error_minutes'], 'f3'),
            ('boosting-31 peak MAE', '3.487', m[PRIMARY]['peak_mae_minutes'], 'f3'),
            ('boosting-31 off-peak MAE', '3.226', m[PRIMARY]['offpeak_mae_minutes'], 'f3'),
            ('comparator peak MAE', '3.884', m[COMPARATOR]['peak_mae_minutes'], 'f3'),
            ('comparator off-peak MAE', '3.858', m[COMPARATOR]['offpeak_mae_minutes'], 'f3'),
            ('boosting-31 mean signed error', '-0.376', m[PRIMARY]['mean_signed_error_minutes'], 'f3'),
            ('comparator mean signed error', '-1.121', m[COMPARATOR]['mean_signed_error_minutes'], 'f3'),
            ('May dry run: boosting-31 mean signed error', '-1.512', may[PRIMARY]['mse'], 'f3'),
            ('May dry run: comparator mean signed error', '-1.978', may[COMPARATOR]['mse'], 'f3'),
            ('May dry run: boosting-31 MAE', '3.662', may[PRIMARY]['mae'], 'f3'),
            ('May dry run: comparator MAE', '4.303', may[COMPARATOR]['mae'], 'f3'),
            ('May dry run: pooled MAE', '4.000', may['route_median_weekly_factor']['mae'], 'f3'),
            ('May dry run: reduction vs comparator', '14.9%', may['reduction_vs_comparator'], 'pct'),
            ('May dry run: reduction vs pooled', '8.4%', may['reduction_vs_pooled'], 'pct')]
    pairs = {(r['model_a'], r['model_b']): r for r in V['pairwise']}
    rr = pairs[('route_median', 'route_hour_median')]
    out += [('pairwise: significant pairs', '20', sum(r['significantly_better'] is not None for r in V['pairwise']), 'int'),
            ('pairwise route vs route+hour difference', '0.004', rr['mean_difference_a_minus_b_minutes'], 'f3'),
            ('pairwise route vs route+hour low', '-0.010', rr['ci95_minutes'][0], 'f3'),
            ('pairwise route vs route+hour high', '0.019', rr['ci95_minutes'][1], 'f3'),
            ('pairwise route vs route+hour Holm p', '0.545', rr['holm_adjusted_p_value'], 'ptxt'),
            ('pairwise: models boosting-31 is significantly better than', '6',
             sum(r['significantly_better'] == PRIMARY for r in V['pairwise']), 'int')]
    t2 = {(r['model_a'], r['model_b']): r for r in V['table2']}
    rc, rh = t2[('route_median', COMPARATOR)], t2[('route_median', 'route_hour_median')]
    out += [('Table 2: route vs comparator dates route lower', '9', rc['dates_a_lower'], 'int'),
            ('Table 2: route vs comparator dates comparator lower', '21', rc['dates_b_lower'], 'int'),
            ('Table 2: route vs comparator Holm sign-test p', '0.086', rc['sign_test_p_holm'], 'ptxt'),
            ('Table 2: route vs route+hour day low', '-0.022', rh['day_bootstrap_ci95_minutes'][0], 'f3'),
            ('Table 2: route vs route+hour day high', '0.030', rh['day_bootstrap_ci95_minutes'][1], 'f3'),
            ('Table 2: route vs route+hour Holm bootstrap p', '0.750', rh['bootstrap_p_holm'], 'ptxt')]
    a = C['exploratory/anchor_january_april_training/booster_vs_baseline']
    pa = C['exploratory/anchor_january_april_training/primary_booster_vs_anchor_booster']
    f1 = C['exploratory/month_input_january_april_training/anchor_booster_vs_anchor_no_month']
    for label, c, vals in (('anchor boosting vs anchor baseline', a, ('3.357', '3.980', '-0.623', '-0.653', '-0.593', '-0.664', '-0.582')),
                           ('primary vs anchor boosting', pa, ('3.324', '3.357', '-0.033', '-0.047', '-0.019', '-0.058', '-0.010')),
                           ('F1 anchor boosting vs anchor no-month', f1, ('3.357', '3.386', '-0.029', '-0.037', '-0.020', '-0.044', '-0.012'))):
        got = (c['mae_model_minutes'], c['mae_comparator_minutes'], c['paired_by_trip']['mean_difference_minutes'],
               c['paired_by_trip']['ci95_minutes'][0], c['paired_by_trip']['ci95_minutes'][1],
               c['day_cluster_bootstrap']['difference_ci95_minutes'][0],
               c['day_cluster_bootstrap']['difference_ci95_minutes'][1])
        for part, printed, value in zip(('model MAE', 'comparator MAE', 'difference', 't low', 't high', 'day low', 'day high'),
                                        vals, got):
            out.append((f'{label}: {part}', printed, value, 'f3'))
    out.append(('anchor reduction', '15.6%', a['relative_mae_reduction'], 'pct'))
    cy = C['exploratory/cyclical_baseline/cyclical_vs_primary_comparator']
    bc = C['exploratory/cyclical_baseline/primary_model_vs_cyclical']
    out += [('cyclical MAE', '3.869', m['route_hour_of_week_median']['mae_minutes'], 'f3'),
            ('cyclical minus comparator', '0.001', cy['paired_by_trip']['mean_difference_minutes'], 'f3'),
            ('cyclical minus comparator t low', '-0.000', cy['paired_by_trip']['ci95_minutes'][0], 'f3'),
            ('cyclical minus comparator t high', '0.002', cy['paired_by_trip']['ci95_minutes'][1], 'f3'),
            ('cyclical minus comparator day low', '-0.000', cy['day_cluster_bootstrap']['difference_ci95_minutes'][0], 'f3'),
            ('cyclical minus comparator day high', '0.002', cy['day_cluster_bootstrap']['difference_ci95_minutes'][1], 'f3'),
            ('boosting minus cyclical', '-0.544', bc['paired_by_trip']['mean_difference_minutes'], 'f3'),
            ('boosting minus cyclical t low', '-0.575', bc['paired_by_trip']['ci95_minutes'][0], 'f3'),
            ('boosting minus cyclical t high', '-0.514', bc['paired_by_trip']['ci95_minutes'][1], 'f3')]
    pc = C['exploratory/pooled_weekly_cycle_baseline/pooled_weekly_vs_primary_comparator']
    pr = C['exploratory/pooled_weekly_cycle_baseline/pooled_weekly_vs_route_median']
    for label, c, vals in (('pooled minus comparator', pc, ('-0.267', '-0.287', '-0.246', '-0.305', '-0.228')),
                           ('pooled minus route median', pr, ('-0.333', '-0.352', '-0.314', '-0.392', '-0.272'))):
        got = (c['paired_by_trip']['mean_difference_minutes'], c['paired_by_trip']['ci95_minutes'][0],
               c['paired_by_trip']['ci95_minutes'][1], c['day_cluster_bootstrap']['difference_ci95_minutes'][0],
               c['day_cluster_bootstrap']['difference_ci95_minutes'][1])
        for part, printed, value in zip(('difference', 't low', 't high', 'day low', 'day high'), vals, got):
            out.append((f'{label}: {part}', printed, value, 'f3'))
    for name, mae, d, lo, hi in (('zones_only', '3.729', '-0.405', '-0.431', '-0.379'),
                                 ('no_destination', '5.862', '-2.538', '-2.587', '-2.488'),
                                 ('no_origin', '5.747', '-2.422', '-2.471', '-2.374')):
        c = C[f'exploratory/feature_controls/{name}']
        out += [(f'{name} MAE', mae, m[name]['mae_minutes'], 'f3'),
                (f'boosting minus {name}', d, c['paired_by_trip']['mean_difference_minutes'], 'f3'),
                (f'boosting minus {name} t low', lo, c['paired_by_trip']['ci95_minutes'][0], 'f3'),
                (f'boosting minus {name} t high', hi, c['paired_by_trip']['ci95_minutes'][1], 'f3')]
    lc = {r['fraction']: r for r in V['learning_curve']}
    for frac, vals in (('1/4', ('3.543', '3.519', '3.578', '4.519', '4.506', '4.526', '-0.976')),
                       ('1/2', ('3.423', '3.415', '3.429', '4.164', '4.157', '4.172', '-0.741'))):
        r = lc[frac]
        got = (r['primary_model_mae_mean'], r['primary_model_mae_min'], r['primary_model_mae_max'],
               r['comparator_mae_mean'], r['comparator_mae_min'], r['comparator_mae_max'], r['mean_difference_minutes'])
        for part, printed, value in zip(('boosting mean', 'boosting min', 'boosting max', 'comparator mean',
                                         'comparator min', 'comparator max', 'mean difference'), vals, got):
            out.append((f'learning curve {frac}: {part}', printed, value, 'f3'))
    r = lc['1/1']
    out += [('learning curve 1/1: boosting', '3.324', r['primary_model_mae_mean'], 'f3'),
            ('learning curve 1/1: comparator', '3.868', r['comparator_mae_mean'], 'f3'),
            ('learning curve 1/1: difference', '-0.543', r['mean_difference_minutes'], 'f3'),
            ('unseen-route test trips', '74', V['test_sample']['routes_unseen_in_primary_training'], 'int'),
            ('duplicated trip keys', '3', V['test_sample']['duplicate_trip_keys'], 'int'),
            ('cyclical level counts route_hour_of_week', '269',
             V['results']['exploratory']['cyclical_baseline']['fallback_counts'].get('route_hour_of_week'), 'int')]
    if refit_extra:
        w = refit_extra['weekly_factor']
        out += [('pooled factors min', '0.608', w['factor_min'], 'f3'), ('pooled factors max', '1.241', w['factor_max'], 'f3'),
                ('pooled factor training trips', '124989', w['training_rows'], 'int'),
                ('fewest training trips in a slot', '23', w['min_trips'], 'int')]
    return out


def render(value, kind):
    if value is None:
        return 'None'
    if kind == 'int':
        return str(int(value))
    if kind == 'f2':
        return f'{value:.2f}'
    if kind == 'f3':
        return f'{value:.3f}'
    if kind == 'f5':
        return f'{value:.5f}'
    if kind == 'f6':
        return f'{value:.6f}'
    if kind == 'pct':
        return f'{100 * value:.1f}%'
    if kind == 'e1':
        return f'{value:.1e}'
    if kind == 'ptxt':
        return ptxt(value)
    raise ValueError(kind)


# ---------------------------------------------------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project-root', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    root = args.project_root.resolve()
    out = args.out.resolve()
    if out != root / 'final_2026-11-21' / 'independent_check':
        raise SystemExit(f'--out must be final_2026-11-21/independent_check under the project root, not {out}')
    P = {'root': root, 'plan': root / 'final_2026-11-21' / 'plan', 'out': out}
    rec = Recorder()
    started = dt.datetime.now(dt.timezone.utc)
    rec.say(f'Independent check started {started.isoformat()} (UTC); python {sys.version.split()[0]}')
    watched = [P['plan'], root / 'final_test_data_2026-11-21', root / 'taxi', root / 'final_report_draft_2026-11-16',
               root / 'final_2026-11-21' / 'provenance']
    before = tree_snapshot(watched)

    integrity, frozen, record = part1(rec, P)

    runtime = root / 'taxi' / '.runtime'
    sys.path.insert(0, str(runtime))
    import numpy as np
    import pandas as pd
    import pyarrow
    import scipy
    import sklearn
    import threadpoolctl
    environment = {'python': sys.version.split()[0], 'numpy': np.__version__, 'pandas': pd.__version__,
                   'pyarrow': pyarrow.__version__, 'scipy': scipy.__version__, 'scikit-learn': sklearn.__version__,
                   'threadpoolctl': threadpoolctl.__version__, 'numeric_threads': 2}
    rec.check('environment', 'Pinned library versions of the plan (numpy 2.2.6, pandas 2.2.3, pyarrow 21.0.0, scipy '
                             '1.18.1, scikit-learn 1.7.2, threadpoolctl 3.7.0)',
              (np.__version__, pd.__version__, pyarrow.__version__, scipy.__version__, sklearn.__version__,
               threadpoolctl.__version__) == ('2.2.6', '2.2.3', '21.0.0', '1.18.1', '1.7.2', '3.7.0'), environment)

    values, pred, sample = part2(rec, P, np, pd)
    refit_extra = part3(rec, P, np, pd, pred, sample, values['results'])
    may = may_numbers(P, np, pd)
    rec.check('may', 'Dry run v3 predictions are May 2025 development trips (25,000 rows, month 5 only)',
              may['rows'] == 25000 and may['months'] == [5])

    text = (P['plan'] / 'final_run' / 'Summary.md').read_text()
    expected = summary_lines(values, refit_extra)
    missing = [line for line in expected if line not in text]
    rec.check('summary', f'Summary.md contains every table row and bullet rebuilt from the recomputed values '
                         f'({len(expected)} lines)', not missing, missing or None)

    claim_rows = []
    for label, printed, value, kind in claims(values, may, refit_extra):
        mine = render(value, kind)
        ok = mine == printed.replace('−', '-')
        claim_rows.append({'claim': label, 'printed_in_run_summary': printed, 'recomputed': mine, 'ok': ok})
        if not ok:
            rec.check('run summary', f'{label}: printed {printed}, recomputed {mine}', False)
    rec.check('run summary', f'Numbers quoted in the run summary equal the recomputed values at their printed precision '
                             f'({len(claim_rows)} numbers)', all(row['ok'] for row in claim_rows))

    after = tree_snapshot(watched)
    changed = sorted(set(before) ^ set(after) | {k for k in before if k in after and before[k] != after[k]})
    rec.check('footprint', 'No file under plan/, final_test_data/, taxi/, the 11/16 draft or provenance/ was added, '
                           'removed or modified during this check', not changed, changed[:10] or None)

    failed = [c for c in rec.checks if c['ok'] is False]
    passed = [c for c in rec.checks if c['ok'] is True]
    rec.say(f'Checks passed: {len(passed)}; failed: {len(failed)}; notes: '
            f'{sum(c["ok"] is None for c in rec.checks)}')
    p = values['comparisons']['primary_comparison']
    output = {
        'created_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'started_utc': started.isoformat(),
        'checker': 'Independent checker (Claude Code subagent in a workflow run); script independent_check.py',
        'environment': environment, 'integrity': integrity,
        'headline': {'boosting_leaves31_mae': values['metrics'][PRIMARY]['mae_minutes'],
                     'comparator_mae': values['metrics'][COMPARATOR]['mae_minutes'],
                     'relative_reduction': p['relative_mae_reduction'],
                     'paired_by_trip': {k: v for k, v in p['paired_by_trip'].items()},
                     'trip_bootstrap': p['trip_bootstrap'], 'day_cluster_bootstrap': p['day_cluster_bootstrap'],
                     'pickup_zone_cluster_bootstrap': p['pickup_zone_cluster_bootstrap'],
                     'month_comparison': values['comparisons']['secondary_month_comparison'],
                     'criteria': values['criteria']},
        'mae_by_model': {k: v['mae_minutes'] for k, v in values['metrics'].items()},
        'metrics': values['metrics'], 'comparisons': values['comparisons'], 'pairwise': values['pairwise'],
        'table2': values['table2'], 'learning_curve': values['learning_curve'], 'test_sample': values['test_sample'],
        't_critical': {'mine': values['tcrit'], 'scipy': values['tcrit_scipy']},
        'reproduction': refit_extra, 'may_dry_run': may, 'run_summary_claims': claim_rows,
        'checks': rec.checks, 'mismatches': rec.mismatches,
        'files_changed_during_check': changed,
    }
    (out / 'independent_check_output.json').write_text(json.dumps(jsonable(output), indent=1) + '\n')
    (out / 'independent_check_console.txt').write_text('\n'.join(rec.lines) + '\n')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
