"""Tables, figure, numbers and statistical comparisons of the CS441 final project report (version of December 8, 2026).

Every number is read from stored results.
Development (the taxi project, ../../taxi):
  development/                     plan.json, development_summary.json, source_manifest.json (run of Oct 24)
  contrasts_2026-10-25/            plan.json, summary.json, runs.json, group_metrics.csv,
                                   validation_predictions.parquet, verification.json, run_contrasts.py
  rolling_validation_2026-11-09/   Plan.json, Results.json, Fold_Predictions.parquet, Verification.json
  data/raw/taxi_zone_lookup.csv    (count of Manhattan zones only)
  run_development.py               (peak-hour definition only)
Final test on June 2025 (the frozen evaluation of November 21, 2026, ../plan):
  FROZEN.json, Final_Evaluation_Plan.md, run_final_evaluation.py, Test_Source_Record.json,
  Training_Set_Preview.json, logs/Final_Run_Attempts.log
  final_run/                       Completed.json, Results.json, Group_Metrics.csv, Test_Predictions.parquet,
                                   Summary.md, Run_Record.json, Test_Sample_2025_06.parquet
  dry_run_2026-11-21_v3/           DRY_RUN_Completed.json, DRY_RUN_Results.json (May standing in for June)
  ../independent_check/independent_check_output.json  (independent recomputation of the final run)
Command-line demo of Section 5 (../../demo_2026-12-08; no earlier hash recorded, so the content is checked against
final_run/Results.json and final_run/Test_Predictions.parquet):
  Verification.json (refit of M3, compared with final_run/Test_Predictions.parquet), Demo_Examples.json
and from the submitted proposal (targets and planned test size). Before use, each input is compared with the
SHA-256 value recorded by the run that wrote it (taxi/Package_Manifest.json, the rolling Verification.json,
FROZEN.json, final_run/Completed.json and DRY_RUN_Completed.json). No model is fitted. The June 2025 trip file and
its copy in ../plan/test_data are never opened here: June enters only through the outputs of the single final run.

Statistics that are new in this report, computed from the stored per-trip predictions (development only):
  * paired date-bootstrap intervals and two-sided bootstrap p-values for all 21 pairs of the seven May methods,
    with the resampling of run_contrasts.py (31 pickup dates, 10,000 draws, seed 4411025), Holm-adjusted;
  * exact two-sided sign tests over validation dates for the same pairs (Holm-adjusted) and for the four
    rolling folds.
The intervals that earlier runs stored (final model against the baselines and the feature controls, and the four
rolling folds) are recomputed with the same draws and must equal the stored values. Every June number is read from
final_run/Results.json or Group_Metrics.csv; nothing new is computed on June. Before use, the June metrics, paired
t-tests, date- and zone-cluster bootstraps, both pairwise families, group metrics and learning-curve summaries are
recomputed from final_run/Test_Predictions.parquet and must equal the stored values and the independent check.

usage:  python3 -I -B build_report_draft.py           writes generated/, fig_validation.pdf, sources_of_numbers.txt
        python3 -I -B build_report_draft.py --check   after compiling: checks report.tex and report.log
"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import hashlib
import itertools
import json
import re
import sys

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from scipy.stats import t as t_dist
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
FINAL = HERE.parents[1]                                   # CS441/Final_Project
COURSE = FINAL.parent                                      # CS441
TAXI = FINAL / "taxi"
DEV = TAXI / "development"
CON = TAXI / "contrasts_2026-10-25"
ROLL = TAXI / "rolling_validation_2026-11-09"
PROPOSAL = COURSE / "Project_Proposal" / "Formal_Submission_2026-10-31" / "Submitted_Responses.txt"
PLAN = HERE.parent / "plan"                                # final_2026-11-21/plan: frozen plan, script, final run
RUN = PLAN / "final_run"
DRY = PLAN / "dry_run_2026-11-21_v3"                       # the binding dry run named in FROZEN.json
ICHECK = HERE.parent / "independent_check" / "independent_check_output.json"
DEMO = FINAL / "demo_2026-12-08"                          # the command-line demo of Section 5
LOCAL = ZoneInfo("America/Chicago")                        # dates in the text are local (CST) dates
OUT = HERE / "generated"
FIGURE = HERE / "fig_validation.pdf"
SOURCES = HERE / "sources_of_numbers.txt"
ALPHA = 0.05      # familywise level of the Holm adjustment: a choice of this report, not a stored value
BLUE, ORANGE, INK = "#2a78d6", "#eb6834", "#111111"          # validated categorical pair; text ink

# The seven methods of the May comparison, in the order of the development report.
METHODS = [("B1", "global_median", "Global median"),
           ("B2", "route_median", "Route median"),
           ("B3", "route_hour_median", "Route + hour median"),
           ("B4", "route_block_weekend_median", "Route + block + weekend median"),
           ("M1", "ridge", "Ridge regression"),
           ("M2", "boosting_leaves15", None),              # names of M2 and M3 are filled in from the plan
           ("M3", "boosting_leaves31", None)]
# Methods added to the June test after the staff feedback (plan Sections 4 and 6.3), in the order of Table 6.
JUNE_EXTRA = [("B5", "route_hour_of_week_median", "Route + hour-of-week median"),
              ("B6", "route_median_weekly_factor", r"Route median $\times$ weekly factor"),
              ("M3nm", "no_month", "M3 without the month input")]
CONTROLS = [("boosting_leaves31", "All five inputs (M3)"), ("no_month", "All except month"),
            ("zones_only", "Both zones, no time inputs"), ("no_origin", "Destination and time only"),
            ("no_destination", "Pickup and time only")]
SUPPORT = [("20+", "20 or more"), ("5-19", "5 to 19"), ("1-4", "1 to 4"), ("unseen", "0 (unseen)")]
MONTH = {1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June"}

FACTS = {}


def rel(path):
    return str(Path(path).resolve().relative_to(COURSE))


def fact(key, tex, source):
    """A number used in the prose: its LaTeX form, and the stored file and field it comes from."""
    assert re.fullmatch(r"[a-z0-9-]+", key) and key not in FACTS, key
    FACTS[key] = {"tex": tex, "text": plain(tex), "source": source}


def plain(tex):
    s = tex.replace("$", "").replace("\\%", "%").replace("--", "-").replace("\\,", "").replace("\\times 10^", "e")
    return s.replace("{", "").replace("}", "")


def pfmt(p):
    """A p-value for the text: three decimals, or scientific notation below 0.001."""
    return f"{p:.3f}" if p >= 0.001 else sci(p)


f3 = lambda x: f"{x:.3f}"
sg = lambda x: f"${x:+.3f}$"                               # signed, in math mode for a true minus sign
iv = lambda lo, hi: f"[{sg(lo)}, {sg(hi)}]"
pc = lambda x, d=1: f"{100 * x:.{d}f}\\%"
n0 = lambda n: f"{int(n):,}"


def sci(p):
    mantissa, exponent = f"{p:.1e}".split("e")
    return f"${mantissa}\\times 10^{{{int(exponent)}}}$"


def p_is(p):
    """'p = ...' in math mode; below 1e-16 only the bound is given, as in final_run/Summary.md."""
    return r"$p < 10^{-16}$" if p < 1e-16 else f"$p = {pfmt(p).strip('$')}$"


def local_date(iso):
    d = datetime.fromisoformat(iso).astimezone(LOCAL)
    return f"{d:%B} {d.day}, {d.year}"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_inputs():
    """Each stored input must still have the SHA-256 recorded by the run that wrote it."""
    manifest = json.loads((TAXI / "Package_Manifest.json").read_text())["files"]
    rolling = json.loads((ROLL / "Verification.json").read_text())
    expected = {r: manifest[r]["sha256"] for r in (
        "run_development.py", "development/plan.json", "development/development_summary.json",
        "development/source_manifest.json", "contrasts_2026-10-25/run_contrasts.py",
        "contrasts_2026-10-25/plan.json", "contrasts_2026-10-25/summary.json", "contrasts_2026-10-25/runs.json",
        "contrasts_2026-10-25/group_metrics.csv", "contrasts_2026-10-25/validation_predictions.parquet",
        "contrasts_2026-10-25/verification.json", "data/raw/taxi_zone_lookup.csv")}
    expected["rolling_validation_2026-11-09/Fold_Predictions.parquet"] = rolling["predictions_sha256"]
    expected["rolling_validation_2026-11-09/Results.json"] = rolling["results_sha256"]
    rows = []
    for r, digest in expected.items():
        actual = sha(TAXI / r)
        assert actual == digest, f"{r} no longer matches the hash recorded when it was written"
        rows.append((rel(TAXI / r), actual, "equals the recorded hash"))
    for path in (ROLL / "Plan.json", ROLL / "Verification.json", TAXI / "Package_Manifest.json", PROPOSAL):
        rows.append((rel(path), sha(path), "no earlier hash recorded"))
    return rows


def load_final():
    """The June inputs, checked before use: the plan and the script against FROZEN.json, the outputs of the final
    run against final_run/Completed.json, the binding dry run against DRY_RUN_Completed.json; one freeze, one run,
    in the order freeze < recorded June copy < results. The June Parquet file and its copy are never opened."""
    J = lambda p: json.loads(p.read_text())
    frozen, done, source = J(PLAN / "FROZEN.json"), J(RUN / "Completed.json"), J(PLAN / "Test_Source_Record.json")
    preview, dry_done, ic = J(PLAN / "Training_Set_Preview.json"), J(DRY / "DRY_RUN_Completed.json"), J(ICHECK)
    rows = []

    def expect(path, digest, where):
        actual = sha(path)
        assert actual == digest, f"{rel(path)} no longer matches the SHA-256 recorded in {where}"
        rows.append((rel(path), actual, f"equals {where}"))

    expect(PLAN / frozen["plan_file"], frozen["plan_sha256"], "FROZEN.json")
    expect(PLAN / frozen["script_file"], frozen["script_sha256"], "FROZEN.json")
    expect(PLAN / "FROZEN.json", ic["integrity"]["current_hashes"]["frozen_json_sha256"], "the independent check")
    assert (done["run_mode"], done["plan_sha256"], done["script_sha256"]) == ("FINAL", frozen["plan_sha256"], frozen["script_sha256"])
    for name, digest in sorted(done["outputs_sha256"].items()):
        expect(RUN / name, digest, "final_run/Completed.json")
    expect(DRY / "DRY_RUN_Results.json", dry_done["outputs_sha256"]["DRY_RUN_Results.json"], "DRY_RUN_Completed.json")
    for path in (RUN / "Completed.json", PLAN / "Test_Source_Record.json", PLAN / "Training_Set_Preview.json",
                 DRY / "DRY_RUN_Completed.json", PLAN / "logs" / "Final_Run_Attempts.log", ICHECK):
        rows.append((rel(path), sha(path), "no earlier hash recorded"))
    results = J(RUN / "Results.json")
    dry = J(DRY / "DRY_RUN_Results.json")
    assert results["run_mode"] == "FINAL" and results["test_month"] == "2025-06"
    assert dry["run_mode"] == "DRY RUN" and dry["test_month"] == "2025-05"

    # one freeze after the binding dry run, the June copy recorded after it, one completed run
    t = datetime.fromisoformat
    dl = frozen["test_file_download_record"]
    assert frozen["refreeze"] is None and not frozen["test_copy_present_at_freeze"] and frozen["dry_run_cross_checks_all_passed"]
    assert frozen["dry_run_evidence"] == f"{DRY.name}/DRY_RUN_Completed.json" and dry_done["dry_run_cross_checks_all_passed"]
    assert dry_done["script_sha256"] == frozen["script_sha256"]
    assert dry_done["plan_sha256_without_status_line"] == frozen["plan_sha256_without_status_line"]
    assert (source["sha256"], source["bytes"], source["frozen_utc"]) == (dl["sha256"], dl["bytes"], frozen["frozen_utc"])
    assert source["matches_download_record"] and frozen["sealed_test_file_at_freeze"]["size_equals_download_record"]
    assert t(dry_done["completed_utc"]) < t(frozen["frozen_utc"]) < t(source["recorded_utc"]) < t(results["created_utc"]) < t(done["completed_utc"])
    assert sorted(p.relative_to(PLAN).as_posix() for p in PLAN.rglob("Completed.json")) == ["final_run/Completed.json"]
    assert not list(PLAN.glob("FROZEN_superseded*")) and not list(RUN.glob("Run_Record_earlier_attempt*"))
    attempts = (PLAN / "logs" / "Final_Run_Attempts.log").read_text()
    assert re.findall(r"^Attempt (\d+): started", attempts, re.M) == ["1"]
    assert re.findall(r"^Attempt (\d+): ended .*exit code (\d+), RUN COMPLETE", attempts, re.M) == [("1", "0")]
    # the independent check found no mismatch and changed nothing
    assert ic["mismatches"] == [] and ic["files_changed_during_check"] == []
    assert all(c["ok"] in (True, None) for c in ic["checks"])
    final = {"frozen": frozen, "done": done, "source": source, "preview": preview, "dry": dry, "ic": ic,
             "results": results, "gm": pd.read_csv(RUN / "Group_Metrics.csv", dtype={"group": str}),
             "tp": pd.read_parquet(RUN / "Test_Predictions.parquet"),
             "script": (PLAN / frozen["script_file"]).read_text()}
    return final, rows


def same(mine, stored, path):
    """Recursive equality of a recomputed structure and a stored one; numbers to within 1e-9 plus 1e-6 relative
    (p-values far below 1e-16 differ in later digits between SciPy versions). Keys starting with '_' are notes."""
    if isinstance(mine, dict):
        for k, v in mine.items():
            if not k.startswith("_"):
                assert k in stored, f"{path}: {k} missing"
                same(v, stored[k], f"{path}.{k}")
    elif isinstance(mine, (list, tuple)):
        assert len(mine) == len(stored), path
        for i, (a, b) in enumerate(zip(mine, stored)):
            same(a, b, f"{path}[{i}]")
    elif isinstance(mine, float) or isinstance(stored, float):
        assert abs(mine - stored) <= 1e-9 + 1e-6 * abs(stored), (path, mine, stored)
    else:
        assert mine == stored, (path, mine, stored)


def paired_t(d):
    """Paired t-test and 95% t-interval of a mean per-trip difference (the method of run_final_evaluation.py)."""
    n, mean, se = d.size, d.mean(), d.std(ddof=1) / np.sqrt(d.size)
    half = t_dist.ppf(0.975, n - 1) * se
    return {"n": n, "mean_difference_minutes": mean, "ci95_minutes": [mean - half, mean + half],
            "t_statistic": mean / se, "df": n - 1, "p_value_two_sided": 2 * t_dist.sf(abs(mean / se), n - 1)}


def cluster_boot(groups, a, b, draws_n, seed):
    """Paired cluster bootstrap of the trip-weighted MAE difference and relative reduction, with a sign test."""
    keys, inv = np.unique(groups, return_inverse=True)
    cnt, dsum = np.bincount(inv), np.bincount(inv, weights=a - b)
    asum, bsum = np.bincount(inv, weights=a), np.bincount(inv, weights=b)
    dr = np.random.default_rng(seed).integers(0, len(keys), size=(draws_n, len(keys)))
    better, worse = int((asum < bsum).sum()), int((asum > bsum).sum())
    return {"clusters": len(keys), "draws": draws_n, "seed": seed,
            "difference_ci95_minutes": np.quantile(dsum[dr].sum(axis=1) / cnt[dr].sum(axis=1), [0.025, 0.975]).tolist(),
            "relative_reduction_ci95": np.quantile(1 - asum[dr].sum(axis=1) / bsum[dr].sum(axis=1), [0.025, 0.975]).tolist(),
            "clusters_model_better": better, "clusters_model_worse": worse,
            "sign_test_p_value_two_sided": binomtest(better, better + worse, 0.5).pvalue}


def holm(p):
    """Holm step-down adjusted p-values."""
    p = np.asarray(p, float)
    order = np.argsort(p, kind="stable")
    adjusted, running = np.empty(len(p)), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p) - rank) * p[i]))
        adjusted[i] = running
    return adjusted


def boot_p(draws):
    """Two-sided percentile-bootstrap p-value for a zero difference, (k + 1)/(B + 1) on the smaller side."""
    k = min(int(np.sum(draws <= 0)), int(np.sum(draws >= 0)))
    return min(1.0, 2 * (k + 1) / (len(draws) + 1))


def ranges(hours):
    """[7, 8, 9, 16, ...] -> '07:00--09:59 and 16:00--19:59'."""
    spans, start = [], hours[0]
    for a, b in zip(hours, hours[1:] + [None]):
        if b != a + 1:
            spans.append(f"{start:02d}:00--{a:02d}:59")
            start = b
    return " and ".join(spans)


def better_list(ids, dagger):
    order = ["B1", "B2", "B3", "B4", "M1", "M2", "M3"]
    ids = [i for i in order if i in ids]
    if not ids:
        return "none"
    out = []
    if all(b in ids for b in ("B1", "B2", "B3", "B4")) and not any(b in dagger for b in ("B1", "B2", "B3", "B4")):
        out.append("B1--B4")
        ids = [i for i in ids if i not in ("B1", "B2", "B3", "B4")]
    out += [i + ("$^{\\dagger}$" if i in dagger else "") for i in ids]
    return ", ".join(out)


def write(name, lines):
    (OUT / name).write_text("\n".join(lines) + "\n")


def build():
    OUT.mkdir(exist_ok=True)
    hashes = verify_inputs()
    final, final_hashes = load_final()
    J = lambda p: json.loads(p.read_text())
    dev_plan, dev_sum, src_man = J(DEV / "plan.json"), J(DEV / "development_summary.json"), J(DEV / "source_manifest.json")
    con_plan, con_sum, con_runs, con_ver = J(CON / "plan.json"), J(CON / "summary.json"), J(CON / "runs.json"), J(CON / "verification.json")
    roll_plan, roll_res, roll_ver = J(ROLL / "Plan.json"), J(ROLL / "Results.json"), J(ROLL / "Verification.json")
    gm = pd.read_csv(CON / "group_metrics.csv", dtype={"group": str})
    vp = pd.read_parquet(CON / "validation_predictions.parquet")
    fp = pd.read_parquet(ROLL / "Fold_Predictions.parquet")
    zones = pd.read_csv(TAXI / "data" / "raw" / "taxi_zone_lookup.csv")
    proposal = PROPOSAL.read_text()
    code_dev, code_con = (TAXI / "run_development.py").read_text(), (CON / "run_contrasts.py").read_text()

    # ---------------------------------------------------------------- scope: the development folders hold no June data;
    # June enters only through the outputs of the single final run (load_final)
    assert not [p for p in (TAXI / "data" / "raw").iterdir() if "2025-06" in p.name]
    assert dev_plan["test_month"] == 6 and not dev_plan["test_accessed"] and not dev_sum["test_accessed"]
    assert not con_plan["test_accessed"] and not con_sum["test_accessed"] and con_ver["june_not_present_or_read"]
    assert con_ver["all_checks_passed"] and roll_ver["status"] == "passed" and roll_res["source_hashes_unchanged"]
    assert set(vp["month"]) == {5} and set(fp["month"]) == {2, 3, 4, 5}
    S_DEV, S_CON, S_ROLL = rel(DEV), rel(CON), rel(ROLL)

    # ---------------------------------------------------------------- design constants from the stored plans
    peak = [int(h) for h in re.search(r"np\.isin\(h,\[([\d,]+)\]\)", code_con).group(1).split(",")]
    assert peak == [int(h) for h in re.search(r"hours\.isin\(\[([\d,]+)\]\)", code_dev).group(1).split(",")]
    max_dur = int(re.search(r"at most (\d+) minutes", " ".join(dev_plan["filters"])).group(1))
    seed_base = int(re.search(r"seed (\d+)\+month", dev_plan["sampling"]).group(1))
    models_text = " ".join(dev_plan["models"])
    alpha_ridge = re.search(r"ridge alpha=([\d.]+)", models_text).group(1)
    leaves = [int(v) for v in re.search(r"max_leaf_nodes in \{(\d+),(\d+)\}", models_text).groups()]
    cfg = con_plan["model_configuration"]
    assert cfg == roll_plan["booster_parameters"] and cfg["max_leaf_nodes"] == leaves[1] and cfg["loss"] == "absolute_error"
    b3 = re.search(r"Route x hour median with >=(\d+) training observations; route median \(>=(\d+)\)", con_plan["baseline_plan"][0])
    b4 = re.search(r"Route x 3-hour block x weekend median with >=(\d+) observations; route x 3-hour block \(>=(\d+)\), route \(>=(\d+)\)", con_plan["baseline_plan"][1])
    thr = {lvl["level"]: lvl.get("minimum_training_support") for lvl in roll_plan["baseline_fallbacks"]}
    assert [int(v) for v in b4.groups()] == [thr["route_block_weekend"], thr["route_block"], thr["route"]]
    assert int(b3.group(2)) == thr["route"] and f"minimum five training examples" in models_text and thr["route"] == 5
    draws_n, seed = roll_plan["paired_date_bootstrap"]["draws"], roll_plan["paired_date_bootstrap"]["seed"]
    assert f"{draws_n} draws, seed {seed}" in con_plan["uncertainty"]
    target = re.search(r"mean absolute error of at most (\d+) minutes and at least a (\d+)% reduction", proposal)
    june_n = re.search(r"separate ([\d,]+)-trip sample from the June 2025", proposal).group(1)
    manhattan = int((zones["Borough"] == "Manhattan").sum())
    assert "zones.Borough.eq('Manhattan')" in code_dev
    METHODS[5] = ("M2", "boosting_leaves15", f"Boosting, {leaves[0]} leaves")
    METHODS[6] = ("M3", "boosting_leaves31", f"Boosting, {leaves[1]} leaves (final)")
    ID = {col: i for i, col, _ in METHODS}

    fact("zones-manhattan", str(manhattan), f"{rel(TAXI / 'data/raw/taxi_zone_lookup.csv')}: rows with Borough = Manhattan")
    fact("max-duration", str(max_dur), f"{S_DEV}/plan.json: filters")
    fact("seed-base", str(seed_base), f"{S_DEV}/plan.json: sampling")
    fact("sample-per-month", n0(dev_plan["sample_per_month"]), f"{S_DEV}/plan.json: sample_per_month")
    fact("train-n", n0(dev_sum["training_n"]), f"{S_DEV}/development_summary.json: training_n")
    fact("valid-n", n0(dev_sum["validation_n"]), f"{S_DEV}/development_summary.json: validation_n")
    fact("june-n", june_n, f"{rel(PROPOSAL)}: 4b_test_data")
    fact("target-mae", target.group(1), f"{rel(PROPOSAL)}: 3b_required_performance")
    fact("target-red", target.group(2) + "\\%", f"{rel(PROPOSAL)}: 3b_required_performance")
    fact("peak-def", ranges(peak), f"{rel(CON / 'run_contrasts.py')} and {rel(TAXI / 'run_development.py')}: peak hours")
    fact("ridge-alpha", alpha_ridge, f"{S_DEV}/plan.json: models")
    fact("leaves-small", str(leaves[0]), f"{S_DEV}/plan.json: models")
    fact("leaves-large", str(leaves[1]), f"{S_DEV}/plan.json: models; {S_CON}/plan.json: model_configuration")
    fact("max-iter", str(cfg["max_iter"]), f"{S_CON}/plan.json: model_configuration.max_iter")
    fact("lr", str(cfg["learning_rate"]), f"{S_CON}/plan.json: model_configuration.learning_rate")
    fact("seed-model", str(cfg["random_state"]), f"{S_CON}/plan.json: model_configuration.random_state")
    fact("thr-route", str(thr["route"]), f"{S_ROLL}/Plan.json: baseline_fallbacks; {S_CON}/plan.json: baseline_plan")
    fact("thr-route-hour", b3.group(1), f"{S_CON}/plan.json: baseline_plan")
    fact("thr-rbw", str(thr["route_block_weekend"]), f"{S_ROLL}/Plan.json: baseline_fallbacks")
    fact("thr-rb", str(thr["route_block"]), f"{S_ROLL}/Plan.json: baseline_fallbacks")
    fact("draws", n0(draws_n), f"{S_ROLL}/Plan.json: paired_date_bootstrap.draws; {S_CON}/plan.json: uncertainty")
    fact("boot-seed", str(seed), f"{S_ROLL}/Plan.json: paired_date_bootstrap.seed; {S_CON}/plan.json: uncertainty")
    fact("sklearn", con_sum["environment"]["sklearn"], f"{S_CON}/summary.json: environment.sklearn")
    fact("threads", str(roll_res["environment"]["numeric_threads"]), f"{S_ROLL}/Results.json: environment.numeric_threads")
    fits = [v["training_seconds"] for k, v in dev_sum["metrics"].items() if k.startswith("boosting")]
    fits += [v["training_seconds"] for v in con_runs.values()] + [f["booster_fit_seconds"] for f in roll_res["folds"]]
    # Section 5.1: "Every stored boosting fit, on up to <j-train-n> training trips, took between <fit-min> and <fit-max>
    # seconds on the development computer (<threads> CPU threads)". The development fits use at most <train-n> trips; the
    # boosting fits of the final June run (every stored fit except ridge, at most <j-train-n> trips) ran on the same
    # platform with the same thread count (Run_Record.json, hash-checked in load_final) and lie inside the development range.
    assert max([v["training_n"] for v in con_runs.values()] + [f["training_trips"] for f in roll_res["folds"]]) <= dev_sum["training_n"]
    june_fits = [v for k, v in final["results"]["fit_seconds"].items() if k != "ridge"]
    run_env = json.loads((RUN / "Run_Record.json").read_text())["environment"]
    assert (run_env["platform"], run_env["numeric_threads"]) == (roll_res["environment"]["platform"], roll_res["environment"]["numeric_threads"])
    assert len(june_fits) == 14 and min(fits) <= min(june_fits) and max(june_fits) <= max(fits)
    assert final["results"]["training_sets"]["primary_expanding_window"]["rows"] >= dev_sum["training_n"]
    fact("fit-min", f"{min(fits):.1f}", f"{S_CON}/runs.json: training_seconds (minimum over all stored boosting fits; "
         f"the June fits in {rel(RUN)}/Results.json fit_seconds lie inside the range)")
    fact("fit-max", f"{max(fits):.1f}", f"{S_DEV}/development_summary.json: metrics.boosting_leaves31.training_seconds (maximum)")
    run_day = datetime.fromisoformat(dev_plan["created_at"]).date()
    fact("download-date", f"{run_day:%B} {run_day.day}, {run_day.year}", f"{S_DEV}/plan.json: created_at")
    trip_bytes = sum(e["bytes"] for e in src_man if e["name"].startswith("yellow_tripdata_2025-"))
    assert sorted(e["name"] for e in src_man if e["name"].startswith("yellow")) == [f"yellow_tripdata_2025-0{m}.parquet" for m in range(1, 6)]
    fact("download-mb", f"{trip_bytes / 1e6:.1f}", f"{S_DEV}/source_manifest.json: bytes of the five monthly files")

    # ---------------------------------------------------------------- Table 1: data by month (June: the final run)
    months = dev_sum["filters_by_month"]
    assert [m["month"] for m in months] == [1, 2, 3, 4, 5]
    raw, valid = sum(m["raw"] for m in months), sum(m["valid"] for m in months)
    shares = [m["valid"] / m["raw"] for m in months]
    fact("raw-total", n0(raw), f"{S_DEV}/development_summary.json: sum of filters_by_month.raw")
    fact("eligible-total", n0(valid), f"{S_DEV}/development_summary.json: sum of filters_by_month.valid")
    fact("elig-min", pc(min(shares)), f"{S_DEV}/development_summary.json: filters_by_month valid/raw (lowest month)")
    fact("elig-max", pc(max(shares)), f"{S_DEV}/development_summary.json: filters_by_month valid/raw (highest month)")
    s6 = final["results"]["sampling"]
    assert s6["month"] == dev_plan["test_month"] and f"{s6['sample']:,}" == june_n
    rows = [r"\begin{tabular}{@{}llrrrr@{}}", r"\toprule",
            r"Month (2025) & Role & Raw records & Eligible records & Eligible share & Sample \\", r"\midrule"]
    for m in months:
        role = "validation" if m["month"] == dev_plan["validation_month"] else "training"
        rows.append(f"{MONTH[m['month']]} & {role} & {n0(m['raw'])} & {n0(m['valid'])} & {pc(m['valid'] / m['raw'])} & {n0(m['sample'])} \\\\")
    rows += [r"\midrule", f"January--May & & {n0(raw)} & {n0(valid)} & {pc(valid / raw)} & {n0(sum(m['sample'] for m in months))} \\\\",
             r"\midrule", f"{MONTH[s6['month']]} & final test & {n0(s6['raw'])} & {n0(s6['valid'])} & {pc(s6['valid'] / s6['raw'])} & {n0(s6['sample'])} \\\\",
             r"\bottomrule", r"\end{tabular}"]
    write("tab_data.tex", rows)

    # ---------------------------------------------------------------- May validation: recompute, reproduce, compare
    y = vp["duration_minutes"].to_numpy()
    is_peak = np.isin(vp["hour"].to_numpy(), peak)
    err = {}
    for col in con_sum["metrics"]:
        e = np.abs(y - vp[col].to_numpy())
        err[col] = e
        stored = con_sum["metrics"][col]
        mine = {"mae_minutes": e.mean(), "p90_absolute_error_minutes": np.quantile(e, 0.9),
                "peak_mae_minutes": e[is_peak].mean(), "offpeak_mae_minutes": e[~is_peak].mean()}
        assert all(abs(mine[k] - stored[k]) < 1e-9 for k in mine), col
    for _, col, _ in METHODS[:2] + METHODS[4:]:
        assert all(abs(dev_sum["metrics"][col][k] - con_sum["metrics"][col][k]) < 1e-12 for k in ("mae_minutes", "p90_absolute_error_minutes"))
    dates = pd.to_datetime(vp["tpep_pickup_datetime"]).dt.date.astype(str).to_numpy()
    days = np.unique(dates)
    masks = [dates == d for d in days]
    counts = np.array([m.sum() for m in masks])
    draws = np.random.default_rng(seed).integers(0, len(days), size=(draws_n, len(days)))

    def boot_may(diff):          # exactly the resampling of run_contrasts.py
        sums = np.array([diff[m].sum() for m in masks])
        return sums[draws].sum(axis=1) / counts[draws].sum(axis=1)

    anchor = err["boosting_leaves31"]
    for other, c in con_sum["comparisons"].items():
        q = np.quantile(boot_may(anchor - err[other]), [0.025, 0.975])
        assert np.allclose(q, c["paired_day_bootstrap_95"], rtol=0, atol=1e-12), other
        assert abs((anchor - err[other]).mean() - c["difference_full_minus_comparator_minutes"]) < 1e-12
    daily = {col: np.array([err[col][m].mean() for m in masks]) for _, col, _ in METHODS}
    pairs = []
    for (ia, a, _), (ib, b, _) in itertools.combinations(METHODS, 2):
        diff = err[a] - err[b]
        bs = boot_may(diff)
        lo, hi = np.quantile(bs, [0.025, 0.975])
        wins_a, wins_b = int((daily[a] < daily[b]).sum()), int((daily[b] < daily[a]).sum())
        pairs.append({"method_a": ia, "method_b": ib, "column_a": a, "column_b": b,
                      "mae_a": err[a].mean(), "mae_b": err[b].mean(), "mae_a_minus_b": diff.mean(),
                      "ci95_low": lo, "ci95_high": hi, "bootstrap_p": boot_p(bs),
                      "dates_a_lower": wins_a, "dates_b_lower": wins_b, "dates": len(days),
                      "sign_test_p": binomtest(wins_a, wins_a + wins_b, 0.5).pvalue})
    pw = pd.DataFrame(pairs)
    pw["bootstrap_p_holm"], pw["sign_test_p_holm"] = holm(pw["bootstrap_p"]), holm(pw["sign_test_p"])
    pw["significant_bootstrap_holm"] = pw["bootstrap_p_holm"] < ALPHA
    pw["significant_sign_test_holm"] = pw["sign_test_p_holm"] < ALPHA
    pw.to_csv(OUT / "pairwise_tests_may.csv", index=False, float_format="%.10g")
    P = {(r.method_a, r.method_b): r for r in pw.itertuples()}
    better, dagger = {i: set() for i, _, _ in METHODS}, {i: set() for i, _, _ in METHODS}
    for r in pw.itertuples():
        if r.significant_bootstrap_holm:
            win, lose = (r.method_a, r.method_b) if r.mae_a_minus_b < 0 else (r.method_b, r.method_a)
            better[win].add(lose)
            if not r.significant_sign_test_holm:
                dagger[win].add(lose)
            assert r.ci95_high < 0 or r.ci95_low > 0
    m = con_sum["metrics"]
    # claims made in the prose of report.tex
    assert better["M3"] == {"B1", "B2", "B3", "B4", "M1", "M2"}
    for k in ("mae_minutes", "p90_absolute_error_minutes", "peak_mae_minutes", "offpeak_mae_minutes"):
        assert min(m[c][k] for _, c, _ in METHODS) == m["boosting_leaves31"][k], k          # M3 lowest on every metric
    assert min(METHODS[:4], key=lambda t: m[t[1]]["mae_minutes"])[0] == "B4"                 # B4 strongest baseline
    assert m["boosting_leaves31"]["mae_minutes"] < m["boosting_leaves15"]["mae_minutes"]
    assert list(pw.loc[~pw.significant_bootstrap_holm, ["method_a", "method_b"]].itertuples(index=False, name=None)) == [("B2", "B3")]
    assert list(pw.loc[pw.significant_bootstrap_holm != pw.significant_sign_test_holm, ["method_a", "method_b"]].itertuples(index=False, name=None)) == [("B2", "B4")]
    assert m["ridge"]["mae_minutes"] > m["route_median"]["mae_minutes"]
    assert con_sum["comparisons"]["no_month"]["paired_day_bootstrap_95"][1] < 0
    for i, col, _ in METHODS:
        for k, key in (("mae_minutes", "mae"), ("p90_absolute_error_minutes", "p90"), ("peak_mae_minutes", "peak"), ("offpeak_mae_minutes", "off")):
            fact(f"{key}-{i.lower()}", f3(m[col][k]), f"{S_CON}/summary.json: metrics.{col}.{k}")
    cmp_b4 = con_sum["comparisons"]["route_block_weekend_median"]
    fact("red-m3-b4", pc(cmp_b4["relative_mae_reduction_full"]), f"{S_CON}/summary.json: comparisons.route_block_weekend_median.relative_mae_reduction_full")
    fact("diff-m3-b4", sg(cmp_b4["difference_full_minus_comparator_minutes"]), f"{S_CON}/summary.json: comparisons.route_block_weekend_median.difference_full_minus_comparator_minutes")
    fact("ci-m3-b4", iv(*cmp_b4["paired_day_bootstrap_95"]), f"{S_CON}/summary.json: comparisons.route_block_weekend_median.paired_day_bootstrap_95")
    for (a, b) in (("M3", "M2"), ("B4", "B2"), ("B3", "B2"), ("M1", "B2")):
        r = P[(a, b)] if (a, b) in P else None
        if r is None:
            r = P[(b, a)]
            d, lo, hi, wa = -r.mae_a_minus_b, -r.ci95_high, -r.ci95_low, r.dates_b_lower
        else:
            d, lo, hi, wa = r.mae_a_minus_b, r.ci95_low, r.ci95_high, r.dates_a_lower
        tag = f"{a.lower()}-{b.lower()}"
        src = f"{rel(OUT / 'pairwise_tests_may.csv')} (computed by build_report_draft.py from {S_CON}/validation_predictions.parquet)"
        fact(f"diff-{tag}", sg(d), src)
        fact(f"ci-{tag}", iv(lo, hi), src)
        fact(f"days-{tag}", str(wa), src)
        fact(f"bootp-{tag}", f"{r.bootstrap_p_holm:.2f}" if r.bootstrap_p_holm >= 0.01 else f"{r.bootstrap_p_holm:.4f}", src)
        fact(f"signp-{tag}", pfmt(r.sign_test_p_holm), src)
    r = P[("B4", "M3")]
    assert r.dates_b_lower == len(days)                     # M3 has the lower daily MAE than B4 on every May date
    fact("days-m3-b4", str(r.dates_b_lower), f"{rel(OUT / 'pairwise_tests_may.csv')}")
    fact("may-dates", str(len(days)), f"{S_CON}/validation_predictions.parquet: distinct pickup dates")
    fact("n-pairs", str(len(pw)), "build_report_draft.py: pairs of the seven May methods")
    fact("alpha-fw", pc(ALPHA, 0), "build_report_draft.py: ALPHA (familywise level chosen for this report)")
    fact("n-sig-boot", str(int(pw["significant_bootstrap_holm"].sum())), f"{rel(OUT / 'pairwise_tests_may.csv')}")
    fact("n-sig-sign", str(int(pw["significant_sign_test_holm"].sum())), f"{rel(OUT / 'pairwise_tests_may.csv')}")
    # "each with adjusted p = <floor>, the smallest value that <draws> draws allow over <n-pairs> pairs":
    # the smallest bootstrap p is 2/(B+1), and Holm multiplies the smallest p by the number of pairs.
    floor = len(pw) * 2 / (draws_n + 1)
    sig_p = pw.loc[pw.significant_bootstrap_holm, "bootstrap_p_holm"]
    assert (sig_p - floor).abs().max() < 1e-12 and (pw["bootstrap_p_holm"] >= floor - 1e-12).all()
    fact("holm-max-sig", f"{sig_p.max():.4f}", f"{rel(OUT / 'pairwise_tests_may.csv')} (equals {len(pw)} x 2/({draws_n}+1), the smallest attainable value)")
    cov = con_sum["baseline_coverage"]["route_block_weekend_median"]
    for k, key in (("route_block_weekend", "cov-rbw"), ("route_block", "cov-rb"), ("route", "cov-route"), ("global", "cov-global")):
        fact(key, n0(cov[k]), f"{S_CON}/summary.json: baseline_coverage.route_block_weekend_median.{k}")
    fact("cov-rbw-pct", pc(cov["route_block_weekend"] / con_sum["validation_n"]), f"{S_CON}/summary.json: baseline_coverage (share of validation_n)")
    fact("repro-diff", f"{con_sum['reproduction_max_abs_prediction_difference']:g}", f"{S_CON}/summary.json: reproduction_max_abs_prediction_difference")

    rows = [r"\setlength{\tabcolsep}{5pt}%", r"\begin{tabular}{@{}llrrrrll@{}}", r"\toprule",
            r"ID & Method & MAE & P90 & Peak & Off-peak & M3 $-$ method [95\% interval] & Significantly better than \\", r"\midrule"]
    for i, col, name in METHODS:
        vals = [f3(m[col][k]) for k in ("mae_minutes", "p90_absolute_error_minutes", "peak_mae_minutes", "offpeak_mae_minutes")]
        if i == "M3":
            name, vals, cmp = r"\textbf{" + name + "}", [r"\textbf{" + v + "}" for v in vals], "--"
        else:
            r = P[(i, "M3")] if (i, "M3") in P else P[("M3", i)]
            d, lo, hi = (-r.mae_a_minus_b, -r.ci95_high, -r.ci95_low) if r.method_a == i else (r.mae_a_minus_b, r.ci95_low, r.ci95_high)
            cmp = f"{sg(d)} {iv(lo, hi)}"
        rows.append(f"{i} & {name} & " + " & ".join(vals) + f" & {cmp} & {better_list(better[i], dagger[i])} \\\\")
    rows += [r"\bottomrule", r"\end{tabular}"]
    write("tab_may.tex", rows)

    # ---------------------------------------------------------------- rolling-origin folds
    signs, roll_rows = [], [r"\begin{tabular}{@{}lllrrrlr@{}}", r"\toprule",
                            r"\makecell[lb]{Validation\\month} & \makecell[lb]{Training\\months} & \makecell[lb]{Training trips\\(purged)} & B4 MAE & M3 MAE & Reduction & M3 $-$ B4 [95\% interval] & \makecell[rb]{Dates with\\lower M3 MAE} \\",
                            r"\midrule"]
    reductions, total_won, total_dates = [], 0, 0
    for f in roll_res["folds"]:
        mo = int(f["validation_month"][-2:])
        d = fp[fp["month"] == mo]
        yy = d["duration_minutes"].to_numpy()
        eb, ea = np.abs(yy - d["booster"].to_numpy()), np.abs(yy - d["baseline"].to_numpy())
        assert abs(eb.mean() - f["model_mae_minutes"]) < 1e-9 and abs(ea.mean() - f["baseline_mae_minutes"]) < 1e-9
        assert d["baseline_level"].value_counts().to_dict() == f["baseline_fallback_counts"]
        fdays, inv = np.unique(d["tpep_pickup_datetime"].dt.strftime("%Y-%m-%d").to_numpy(), return_inverse=True)
        cnt = np.bincount(inv)
        dr = np.random.default_rng(seed).integers(0, len(fdays), size=(draws_n, len(fdays)))
        bs = np.bincount(inv, weights=eb - ea)[dr].sum(axis=1) / cnt[dr].sum(axis=1)
        assert np.allclose(np.quantile(bs, [0.025, 0.975]), f["paired_date_bootstrap_95_minutes"], rtol=0, atol=1e-12)
        db, da = np.bincount(inv, weights=eb) / cnt, np.bincount(inv, weights=ea) / cnt
        won, lost = int((db < da).sum()), int((db > da).sum())
        assert len(fdays) == f["validation_pickup_dates"]
        signs.append({"validation_month": f["validation_month"], "dates": len(fdays), "dates_m3_lower": won,
                      "dates_b4_lower": lost, "sign_test_p": binomtest(won, won + lost, 0.5).pvalue})
        total_won, total_dates = total_won + won, total_dates + len(fdays)
        reductions.append(f["relative_mae_reduction"])
        tm = f["training_pickup_months"]
        tm_text = MONTH[tm[0]] if len(tm) == 1 else f"{MONTH[tm[0]]}--{MONTH[tm[-1]]}"
        roll_rows.append(f"{MONTH[mo]} & {tm_text} & {n0(f['training_trips'])} ({f['training_labels_purged_at_cutoff']}) & "
                         f"{f3(f['baseline_mae_minutes'])} & {f3(f['model_mae_minutes'])} & {pc(f['relative_mae_reduction'])} & "
                         f"{sg(f['difference_model_minus_baseline_minutes'])} {iv(*f['paired_date_bootstrap_95_minutes'])} & {won} of {len(fdays)} \\\\")
        key = MONTH[mo][:3].lower()
        fact(f"purged-{key}", str(f["training_labels_purged_at_cutoff"]), f"{S_ROLL}/Results.json: folds[{f['validation_month']}].training_labels_purged_at_cutoff")
        fact(f"roll-rbw-{key}", n0(f["baseline_fallback_counts"]["route_block_weekend"]), f"{S_ROLL}/Results.json: folds[{f['validation_month']}].baseline_fallback_counts.route_block_weekend")
        fact(f"roll-global-{key}", n0(f["baseline_fallback_counts"]["global"]), f"{S_ROLL}/Results.json: folds[{f['validation_month']}].baseline_fallback_counts.global")
        fact(f"roll-unseen-{key}", n0(f["unseen_validation_routes"]), f"{S_ROLL}/Results.json: folds[{f['validation_month']}].unseen_validation_routes")
        fact(f"roll-red-{key}", pc(f["relative_mae_reduction"]), f"{S_ROLL}/Results.json: folds[{f['validation_month']}].relative_mae_reduction")
    roll_rows += [r"\bottomrule", r"\end{tabular}"]
    write("tab_rolling.tex", roll_rows)
    pd.DataFrame(signs).to_csv(OUT / "rolling_date_signs.csv", index=False, float_format="%.10g")
    # the proposal targets (MAE at most target-mae minutes, reduction at least target-red) hold in May and every fold
    assert all(f["model_mae_minutes"] <= int(target.group(1)) for f in roll_res["folds"]) and m["boosting_leaves31"]["mae_minutes"] <= int(target.group(1))
    assert min(reductions) >= int(target.group(2)) / 100 and cmp_b4["relative_mae_reduction_full"] >= int(target.group(2)) / 100
    assert all(a > b for a, b in zip(reductions, reductions[1:]))          # "its relative size falls as the history grows"
    # "The month input never takes its validation value in training" (Table 2: months 1-4 -> 5; every rolling fold)
    assert max(dev_plan["training_months"]) < dev_plan["validation_month"] < dev_plan["test_month"]
    assert all(max(f["training_pickup_months"]) < int(f["validation_month"][-2:]) for f in roll_res["folds"])
    fact("roll-red-min", pc(min(reductions)), f"{S_ROLL}/Results.json: folds[].relative_mae_reduction (minimum)")
    fact("roll-red-max", pc(max(reductions)), f"{S_ROLL}/Results.json: folds[].relative_mae_reduction (maximum)")
    assert total_won == total_dates                         # M3 better than B4 on every validation date of every fold
    fact("roll-dates-won", str(total_won), f"{rel(OUT / 'rolling_date_signs.csv')} (computed from {S_ROLL}/Fold_Predictions.parquet)")
    fact("roll-dates", str(total_dates), f"{rel(OUT / 'rolling_date_signs.csv')}")
    fact("roll-sign-pmax", sci(max(s["sign_test_p"] for s in signs)),
         f"{rel(OUT / 'rolling_date_signs.csv')}: largest sign-test p over the four folds")
    may = roll_res["may_comparison_to_october_25"]
    fact("roll-may-mae", f3(roll_res["folds"][-1]["model_mae_minutes"]), f"{S_ROLL}/Results.json: folds[2025-05].model_mae_minutes")
    fact("roll-may-shift", f"{may['current_minus_oct25_model_mae_minutes']:.3f}", f"{S_ROLL}/Results.json: may_comparison_to_october_25.current_minus_oct25_model_mae_minutes")
    assert may["same_validation_rows_and_order"]

    # ---------------------------------------------------------------- design decisions: inputs and training size
    rows_a = [r"\setlength{\tabcolsep}{5pt}%", r"\begin{tabular}{@{}lrl@{}}", r"\toprule",
              r"Inputs of the boosting model & MAE & M3 $-$ control [95\% interval] \\", r"\midrule"]
    for col, label in CONTROLS:
        if col == "boosting_leaves31":
            rows_a.append(f"{label} & {f3(m[col]['mae_minutes'])} & -- \\\\")
            continue
        c = con_sum["comparisons"][col]
        assert con_runs[col]["features"] == con_plan["ablation_plan"][col]
        rows_a.append(f"{label} & {f3(m[col]['mae_minutes'])} & {sg(c['difference_full_minus_comparator_minutes'])} {iv(*c['paired_day_bootstrap_95'])} \\\\")
        fact(f"feat-{col.replace('_', '-')}-mae", f3(m[col]["mae_minutes"]), f"{S_CON}/summary.json: metrics.{col}.mae_minutes")
        fact(f"feat-{col.replace('_', '-')}-diff", sg(c["difference_full_minus_comparator_minutes"]), f"{S_CON}/summary.json: comparisons.{col}.difference_full_minus_comparator_minutes")
        fact(f"feat-{col.replace('_', '-')}-ci", iv(*c["paired_day_bootstrap_95"]), f"{S_CON}/summary.json: comparisons.{col}.paired_day_bootstrap_95")
    rows_a += [r"\bottomrule", r"\end{tabular}"]
    lc = con_sum["learning_curve"]                 # training size: shown in Figure 1c and in the text
    for v in lc:
        k = f"lc-{v['training_n'] // 1000}k"
        fact(f"{k}-n", n0(v["training_n"]), f"{S_CON}/summary.json: learning_curve.training_n")
        fact(f"{k}-mean", f3(v["mean_mae"]), f"{S_CON}/summary.json: learning_curve.mean_mae")
        if v["runs"] > 1:
            fact(f"{k}-range", f"{f3(v['min_mae'])}--{f3(v['max_mae'])}", f"{S_CON}/summary.json: learning_curve.min_mae, max_mae")
    spread = max(v["max_mae"] - v["min_mae"] for v in lc if v["runs"] > 1)
    fact("lc-spread", f3(spread), f"{S_CON}/summary.json: learning_curve max_mae - min_mae (largest)")
    fact("lc-runs", str(max(v["runs"] for v in lc)), f"{S_CON}/summary.json: learning_curve.runs")
    fact("lc-seeds", ", ".join(str(s) for s in con_plan["size_plan"]["subsample_seeds"]), f"{S_CON}/plan.json: size_plan.subsample_seeds")
    assert [v["runs"] for v in lc] == [3, 3, 1] and lc[-1]["training_n"] == con_sum["training_n"]
    write("tab_design_a.tex", rows_a)

    # ---------------------------------------------------------------- route support and hours
    sup = gm[gm["dimension"] == "route_support"].set_index(["group", "model"])
    rows = [r"\setlength{\tabcolsep}{5pt}%", r"\begin{tabular}{@{}lrrrr@{}}", r"\toprule",
            r"\makecell[lb]{Training trips\\on the route} & May trips & B2 & B4 & M3 \\", r"\midrule"]
    for g, label in SUPPORT:
        n = int(sup.loc[(g, "boosting_leaves31"), "n"])
        vals = [f3(sup.loc[(g, c), "mae_minutes"]) for c in ("route_median", "route_block_weekend_median", "boosting_leaves31")]
        rows.append(f"{label} & {n0(n)} & " + " & ".join(vals) + r" \\")
        k = {"20+": "20", "5-19": "519", "1-4": "14", "unseen": "0"}[g]
        fact(f"sup-{k}-label", label, f"{S_CON}/group_metrics.csv: route_support group {g}")
        fact(f"sup-{k}-n", n0(n), f"{S_CON}/group_metrics.csv: route_support {g}, n")
        for c, short in (("route_median", "b2"), ("route_block_weekend_median", "b4"), ("boosting_leaves31", "m3")):
            fact(f"sup-{k}-{short}", f3(sup.loc[(g, c), "mae_minutes"]), f"{S_CON}/group_metrics.csv: route_support {g}, {c}")
    rows += [r"\bottomrule", r"\end{tabular}"]
    write("tab_support.tex", rows)
    assert sum(int(sup.loc[(g, "boosting_leaves31"), "n"]) for g, _ in SUPPORT) == con_sum["validation_n"]
    # "the gain per trip is largest on sparse routes, where the lookup tables fall back to the global median"
    gain = {g: sup.loc[(g, "route_block_weekend_median"), "mae_minutes"] - sup.loc[(g, "boosting_leaves31"), "mae_minutes"] for g, _ in SUPPORT}
    assert min(gain["1-4"], gain["unseen"]) > max(gain["20+"], gain["5-19"])
    assert (vp.loc[vp["training_route_count"] < thr["route"], "route_block_level"] == "global").all()
    hours = gm[gm["dimension"] == "hour"].copy()
    hours["hour"] = hours["group"].astype(int)
    hm = hours.pivot(index="hour", columns="model", values="mae_minutes").sort_index()
    assert list(hm.index) == list(range(24))
    worst, best = hm["boosting_leaves31"].idxmax(), hm["boosting_leaves31"].idxmin()
    fact("hour-worst", f"{worst:02d}:00", f"{S_CON}/group_metrics.csv: hour with the largest boosting_leaves31 MAE")
    fact("hour-worst-mae", f3(hm.loc[worst, "boosting_leaves31"]), f"{S_CON}/group_metrics.csv: hour {worst}, boosting_leaves31")
    fact("hour-best", f"{best:02d}:00", f"{S_CON}/group_metrics.csv: hour with the smallest boosting_leaves31 MAE")
    fact("hour-best-mae", f3(hm.loc[best, "boosting_leaves31"]), f"{S_CON}/group_metrics.csv: hour {best}, boosting_leaves31")
    assert (hm["boosting_leaves31"] < hm["route_block_weekend_median"]).all()             # "in all hours"
    assert sup.loc[("20+", "boosting_leaves31"), "n"] > con_sum["validation_n"] / 2          # "most of the May trips"
    fact("hours-m3-lower", str(int((hm["boosting_leaves31"] < hm["route_block_weekend_median"]).sum())), f"{S_CON}/group_metrics.csv: hours with boosting_leaves31 below route_block_weekend_median")
    fact("hours-n", str(len(hm)), f"{S_CON}/group_metrics.csv: hour groups")

    # ---------------------------------------------------------------- June 2025: the single final run
    june(final, peak=peak, draws_n=draws_n, seed=seed, target=target, june_n=june_n, thr=thr,
         con_sum=con_sum, con_plan=con_plan, reductions=reductions, roll_res=roll_res)

    # ---------------------------------------------------------------- Section 5: the command-line demo
    demo_hashes = demo(final, june_n=june_n, thr=thr)

    # ---------------------------------------------------------------- figure
    make_figure(roll_res["folds"], hm, lc)

    # ---------------------------------------------------------------- facts and sources
    lines = ["% Written by build_report_draft.py from stored results; do not edit by hand.",
             r"\makeatletter"]
    lines += [f"\\expandafter\\def\\csname fact@{k}\\endcsname{{{v['tex']}}}" for k, v in FACTS.items()]
    lines += [r"\makeatother"]
    write("facts.tex", lines)
    (OUT / "facts.json").write_text(json.dumps(FACTS, indent=1) + "\n")
    write_sources(hashes + final_hashes + demo_hashes)
    print(f"wrote {len(FACTS)} numbers, {len(list(OUT.glob('tab_*.tex')))} tables, {FIGURE.name}; pairs significant (bootstrap, Holm): "
          f"{int(pw['significant_bootstrap_holm'].sum())} of {len(pw)}")


def june(F, *, peak, draws_n, seed, target, june_n, thr, con_sum, con_plan, reductions, roll_res):
    """June facts and Tables 6 and 7, read from final_run/Results.json and Group_Metrics.csv after recomputing every
    quoted value from final_run/Test_Predictions.parquet and comparing it with the independent check."""
    R, tp, gm6, dry, ic = F["results"], F["tp"], F["gm"], F["dry"], F["ic"]
    frozen, done, source, preview = F["frozen"], F["done"], F["source"], F["preview"]
    ex, met = R["exploratory"], R["metrics"]
    RES, GM6, DRYR = f"{rel(RUN)}/Results.json", f"{rel(RUN)}/Group_Metrics.csv", f"{rel(DRY)}/DRY_RUN_Results.json"
    PREV, ICO = f"{rel(PLAN)}/Training_Set_Preview.json", rel(ICHECK)
    names = [col for _, col, _ in METHODS]
    code = F["script"]

    # ------------------------------------------------ the frozen script uses the settings of the development analysis
    assert [int(h) for h in re.search(r"^PEAK_HOURS = \(([\d, ]+)\)", code, re.M).group(1).split(",")] == peak
    assert f"\nBOOTSTRAP_DRAWS = {draws_n}\n" in code and f"\nBOOTSTRAP_SEED = {seed} " in code and "\nALPHA = 0.05\n" in code
    assert f"\nTARGET_MAE_MAX_MINUTES = {float(target.group(1))} " in code
    assert f"\nTARGET_RELATIVE_REDUCTION = {int(target.group(2)) / 100:.2f} " in code
    assert R["test_sample"]["rows"] == len(tp) and f"{len(tp):,}" == june_n
    assert (tp["run_mode"] == "FINAL").all() and set(tp["month"]) == {6}

    # ------------------------------------------------ recompute the stored June values from the per-trip predictions
    y = tp["duration_minutes"].to_numpy()
    pk = np.isin(tp["hour"].to_numpy(), peak)
    err = {}
    for col, stored in met.items():
        p = tp[col].to_numpy()
        err[col] = np.abs(y - p)
        same({"n": len(y), "mae_minutes": err[col].mean(), "p90_absolute_error_minutes": np.quantile(err[col], 0.9),
              "peak_mae_minutes": err[col][pk].mean(), "offpeak_mae_minutes": err[col][~pk].mean(),
              "mean_signed_error_minutes": (p - y).mean()}, stored, f"metrics.{col}")
    days = tp["tpep_pickup_datetime"].dt.strftime("%Y-%m-%d").to_numpy()
    zones = tp["PULocationID"].to_numpy()
    assert (len(np.unique(days)), len(np.unique(zones))) == (R["test_sample"]["pickup_dates"], R["test_sample"]["pickup_zones"])
    comparisons = {"primary_comparison": R["primary_comparison"], "secondary_month_comparison": R["secondary_month_comparison"]}
    comparisons.update({f"comparisons_with_primary_model/{k}": v for k, v in R["comparisons_with_primary_model"].items()})
    comparisons.update({f"exploratory/feature_controls/{k}": v for k, v in ex["feature_controls"].items()})
    for block in ("anchor_january_april_training", "month_input_january_april_training", "cyclical_baseline", "pooled_weekly_cycle_baseline"):
        comparisons.update({f"exploratory/{block}/{k}": v for k, v in ex[block].items() if isinstance(v, dict) and "paired_by_trip" in v})
    assert sorted(comparisons) == sorted(ic["comparisons"])
    for name, c in comparisons.items():
        a, b = err[c["model"]], err[c["comparator"]]
        mine = {"mae_model_minutes": a.mean(), "mae_comparator_minutes": b.mean(), "relative_mae_reduction": 1 - a.mean() / b.mean(),
                "paired_by_trip": paired_t(a - b), "day_cluster_bootstrap": cluster_boot(days, a, b, draws_n, seed)}
        if "pickup_zone_cluster_bootstrap" in c:
            mine["pickup_zone_cluster_bootstrap"] = cluster_boot(zones, a, b, draws_n, seed)
        same(mine, c, name)
        same(ic["comparisons"][name], c, f"independent check, {name}")      # includes the trip bootstrap
    # pre-specified pairwise family: trip-level t-tests among the seven main methods, Holm-adjusted
    tt_rows = R["pairwise_paired_t_tests_holm"]
    assert [(r["model_a"], r["model_b"]) for r in tt_rows] == list(itertools.combinations(names, 2))
    tts = [paired_t(err[a] - err[b]) for a, b in itertools.combinations(names, 2)]
    for r, x, h in zip(tt_rows, tts, holm([x["p_value_two_sided"] for x in tts])):
        same({"mean_difference_a_minus_b_minutes": x["mean_difference_minutes"], "ci95_minutes": x["ci95_minutes"],
              "p_value_two_sided": x["p_value_two_sided"], "holm_adjusted_p_value": h,
              "significantly_better": ((r["model_a"] if x["mean_difference_minutes"] < 0 else r["model_b"]) if h < ALPHA else None)},
             r, f"pairwise {r['model_a']}-{r['model_b']}")
    same(ic["pairwise"], tt_rows, "independent check, pairwise")
    # robustness family: the method of Table 2 (date bootstrap with Holm, sign tests over dates with Holm)
    t2 = R["pairwise_table2_method_robustness"]["pairs"]
    keys, inv = np.unique(days, return_inverse=True)
    cnt = np.bincount(inv)
    dr = np.random.default_rng(seed).integers(0, len(keys), size=(draws_n, len(keys)))
    daily = {c: np.bincount(inv, weights=err[c]) / cnt for c in names}
    mine = []
    for a, b in itertools.combinations(names, 2):
        bs = np.bincount(inv, weights=err[a] - err[b])[dr].sum(axis=1) / cnt[dr].sum(axis=1)
        wa, wb = int((daily[a] < daily[b]).sum()), int((daily[b] < daily[a]).sum())
        mine.append({"model_a": a, "model_b": b, "mean_difference_a_minus_b_minutes": (err[a] - err[b]).mean(),
                     "day_bootstrap_ci95_minutes": np.quantile(bs, [0.025, 0.975]).tolist(), "bootstrap_p_value_two_sided": boot_p(bs),
                     "dates": len(keys), "dates_a_lower": wa, "dates_b_lower": wb,
                     "sign_test_p_value_two_sided": binomtest(wa, wa + wb, 0.5).pvalue if wa + wb else 1.0})
    for r, hb, hs in zip(mine, holm([r["bootstrap_p_value_two_sided"] for r in mine]), holm([r["sign_test_p_value_two_sided"] for r in mine])):
        r.update({"bootstrap_p_holm": hb, "sign_test_p_holm": hs, "significant_bootstrap_holm": bool(hb < ALPHA),
                  "significant_sign_test_holm": bool(hs < ALPHA),
                  "significantly_better": (r["model_a"] if r["mean_difference_a_minus_b_minutes"] < 0 else r["model_b"]) if hb < ALPHA else None})
    same(mine, t2, "Table 2 family")
    same(ic["table2"], t2, "independent check, Table 2 family")
    # group metrics: every row of Group_Metrics.csv
    rc = tp["training_route_count"].to_numpy()
    support = np.select([rc >= 20, rc >= 5, rc >= 1], ["20+", "5-19", "1-4"], default="unseen")
    assert set(support) == {g for g, _ in SUPPORT}
    dims = {"hour": tp["hour"].astype(str).to_numpy(), "weekday": tp["weekday"].astype(str).to_numpy(),
            "period": np.where(pk, "peak", "off-peak"), "route_support": support}
    assert len(gm6) == sum(len(np.unique(v)) for v in dims.values()) * gm6["model"].nunique()   # every group, every model
    for r in gm6.itertuples():
        mask = dims[r.dimension] == r.group
        assert int(mask.sum()) == r.n and abs(err[r.model][mask].mean() - r.mae_minutes) < 1e-9, r
    assert set(gm6["model"]) == set(names) | {"route_hour_of_week_median", "route_median_weekly_factor", "no_month"}
    # learning curve summaries from the per-fit metrics
    lc6 = ex["learning_curve"]["rows"]
    seeds = [f["seed"] for f in lc6[0]["fits"]]
    assert seeds == list(con_plan["size_plan"]["subsample_seeds"]) and [r["fraction"] for r in lc6] == ["1/4", "1/2", "1/1"]
    for r in lc6:
        if r["fraction"] == "1/1":
            bo = [met["boosting_leaves31"]["mae_minutes"]]
            co = [met["route_block_weekend_median"]["mae_minutes"]]
        else:
            tag = r["fraction"].replace("/", "of")
            bo = [met[f"lc_boosting_leaves31_{tag}_seed{s}"]["mae_minutes"] for s in seeds]
            co = [met[f"lc_route_block_weekend_median_{tag}_seed{s}"]["mae_minutes"] for s in seeds]
        same({"runs": len(bo), "primary_model_mae_mean": float(np.mean(bo)), "primary_model_mae_min": min(bo),
              "primary_model_mae_max": max(bo), "comparator_mae_mean": float(np.mean(co)), "comparator_mae_min": min(co),
              "comparator_mae_max": max(co), "mean_difference_minutes": float(np.mean(bo) - np.mean(co))}, r, f"learning curve {r['fraction']}")
    same(ic["learning_curve"], lc6, "independent check, learning curve")
    same(ic["metrics"], met, "independent check, metrics")
    same(ic["test_sample"], R["test_sample"], "independent check, test sample")
    for col in ("boosting_leaves31", "route_block_weekend_median", "route_median_weekly_factor"):
        same(ic["may_dry_run"][col], {"mae": dry["metrics"][col]["mae_minutes"], "mse": dry["metrics"][col]["mean_signed_error_minutes"]}, f"dry run {col}")
    same(ic["may_dry_run"]["reduction_vs_pooled"], dry["exploratory"]["pooled_weekly_cycle_baseline"]["primary_model_vs_pooled_weekly"]["relative_mae_reduction"], "dry run reduction")
    ts = ic["reproduction"]["training_structure"]
    same({"distinct_routes": preview["primary_training_distinct_routes"], "median_trips_per_route": preview["primary_training_trips_per_route"]["median"],
          "route_how_cells": preview["primary_training_route_hour_of_week_cells"],
          "cells_with_10_plus": preview["primary_training_route_hour_of_week_cells_with_at_least_10_trips"],
          "trips_in_cells_with_10_plus": preview["primary_training_trips_in_route_hour_of_week_cells_with_at_least_10_trips"]}, ts, "training structure")
    refit = ic["reproduction"]["max_abs_difference_vs_stored_predictions"]
    assert refit and all(v == 0.0 for v in refit.values())

    # ------------------------------------------------ claims made in the prose (checked here, stated in report.tex)
    pcmp, mcmp, crit = R["primary_comparison"], R["secondary_month_comparison"], R["criteria"]
    tmae, tred = float(target.group(1)), int(target.group(2)) / 100
    assert all(crit.values()) and R["result_statement"]["outcome"] == "targets_met_and_significant"
    assert not R["result_statement"]["unmet_targets"] and not R["result_statement"]["failed_robustness_checks"]
    assert met["boosting_leaves31"]["mae_minutes"] <= tmae and pcmp["relative_mae_reduction"] >= tred
    assert pcmp["trip_bootstrap"]["relative_reduction_ci95"][0] >= tred and pcmp["paired_by_trip"]["ci95_minutes"][1] < 0
    assert pcmp["day_cluster_bootstrap"]["difference_ci95_minutes"][1] < 0 and pcmp["pickup_zone_cluster_bootstrap"]["difference_ci95_minutes"][1] < 0
    for k in ("mae_minutes", "p90_absolute_error_minutes", "peak_mae_minutes", "offpeak_mae_minutes"):
        assert min(met[c][k] for c in names) == met["boosting_leaves31"][k], k                 # M3 lowest of the seven
    assert min(names[:4], key=lambda c: met[c]["mae_minutes"]) == "route_block_weekend_median"   # B4 best of B1-B4
    pooled, cyc = ex["pooled_weekly_cycle_baseline"], ex["cyclical_baseline"]
    m_b6, b6_b4, b6_b2 = pooled["primary_model_vs_pooled_weekly"], pooled["pooled_weekly_vs_primary_comparator"], pooled["pooled_weekly_vs_route_median"]
    assert met["route_median_weekly_factor"]["mae_minutes"] < met["route_block_weekend_median"]["mae_minutes"]   # B6 beats B4 on June
    assert m_b6["relative_mae_reduction"] < tred and m_b6["paired_by_trip"]["ci95_minutes"][1] < 0 and m_b6["day_cluster_bootstrap"]["difference_ci95_minutes"][1] < 0
    assert b6_b4["paired_by_trip"]["ci95_minutes"][1] < 0 and b6_b2["paired_by_trip"]["ci95_minutes"][1] < 0
    dmet, dpool = dry["metrics"], dry["exploratory"]["pooled_weekly_cycle_baseline"]["primary_model_vs_pooled_weekly"]
    assert dmet["route_median_weekly_factor"]["mae_minutes"] < dmet["route_block_weekend_median"]["mae_minutes"]  # ... and on May
    assert abs(dmet["boosting_leaves31"]["mae_minutes"] - roll_res["folds"][-1]["model_mae_minutes"]) < 1e-9   # dry run = May fold
    anc = ex["anchor_january_april_training"]
    a_b4, m_a = anc["booster_vs_baseline"], anc["primary_booster_vs_anchor_booster"]
    assert a_b4["mae_model_minutes"] <= tmae and a_b4["relative_mae_reduction"] >= tred and a_b4["paired_by_trip"]["ci95_minutes"][1] < 0
    assert m_a["paired_by_trip"]["ci95_minutes"][1] < 0
    nonsig = [(r["model_a"], r["model_b"]) for r in tt_rows if r["significantly_better"] is None]
    assert nonsig == [("route_median", "route_hour_median")]                    # "as on May, the exception is B3 against B2"
    differ = [(r["model_a"], r["model_b"]) for r, s in zip(t2, tt_rows) if r["significantly_better"] != s["significantly_better"]]
    assert differ == []                                                         # "the same verdict on every pair"
    sign_off = [(r["model_a"], r["model_b"]) for r in t2 if r["significant_bootstrap_holm"] != r["significant_sign_test_holm"]]
    assert sign_off == [("route_median", "route_block_weekend_median")]         # "again its sign test does not confirm B4 over B2"
    hm6 = gm6[gm6["dimension"] == "hour"].assign(hour=lambda d: d["group"].astype(int)).pivot(index="hour", columns="model", values="mae_minutes")
    assert list(hm6.index) == list(range(24)) and (hm6["boosting_leaves31"] < hm6["route_block_weekend_median"]).all()
    sup6 = gm6[gm6["dimension"] == "route_support"].set_index(["group", "model"])["mae_minutes"]
    gain6 = {g: sup6[(g, "route_block_weekend_median")] - sup6[(g, "boosting_leaves31")] for g, _ in SUPPORT}
    assert min(gain6["1-4"], gain6["unseen"]) > max(gain6["20+"], gain6["5-19"])
    order6 = [met[c]["mae_minutes"] for c in ("no_destination", "no_origin", "zones_only", "boosting_leaves31")]
    order5 = [con_sum["metrics"][c]["mae_minutes"] for c in ("no_destination", "no_origin", "zones_only", "boosting_leaves31")]
    assert order6 == sorted(order6, reverse=True) and order5 == sorted(order5, reverse=True)   # "the order seen on May"
    table6 = names + [c for _, c, _ in JUNE_EXTRA]
    assert all(met[c]["mean_signed_error_minutes"] < 0 for c in table6)
    assert abs(met["boosting_leaves31"]["mean_signed_error_minutes"]) < abs(dmet["boosting_leaves31"]["mean_signed_error_minutes"])
    rd = mcmp["reading"]
    assert rd["direction"] == "no_significant_difference" and not rd["day_cluster_interval_excludes_zero"]
    diag = ex["month_feature_diagnostic"]
    assert diag["max_abs_change_when_month_set_to_latest_training_month"] == 0.0 == ic["reproduction"]["month_diagnostic_max_abs_change"]
    am = ex["month_input_january_april_training"]["anchor_booster_vs_anchor_no_month"]
    assert am["paired_by_trip"]["ci95_minutes"][1] < 0 and am["day_cluster_bootstrap"]["difference_ci95_minutes"][1] < 0
    lev = cyc["fallback_counts"]
    hw = lev["route_hour_of_week"]
    outside = tp["cyclical_level"].to_numpy() != "route_hour_of_week"
    assert int((~outside).sum()) == hw and R["sanity_checks"]["cyclical_equals_comparator_outside_hour_of_week_cells"]
    assert (tp["route_hour_of_week_median"].to_numpy()[outside] == tp["route_block_weekend_median"].to_numpy()[outside]).all()
    b5_b4 = cyc["cyclical_vs_primary_comparator"]["paired_by_trip"]["ci95_minutes"]
    assert b5_b4[0] < 0 < b5_b4[1]
    cyc_thr = int(re.search(r"median with at least (\d+) training trips", cyc["definition"]).group(1))
    fe = pooled["factor_estimation"]
    assert cyc_thr == thr["route_block_weekend"] == fe["min_training_trips_per_slot_for_a_factor"]
    assert fe["slots_with_a_factor"] == fe["slots"] == preview["primary_training_trips_per_hour_of_week_slot"]["slots"]
    assert fe["training_trips_per_slot"]["min"] == preview["primary_training_trips_per_hour_of_week_slot"]["min"] >= cyc_thr
    q, h, full = lc6
    for r in lc6:
        assert r["mean_difference_minutes"] < 0
    assert q["primary_model_mae_mean"] > h["primary_model_mae_mean"] > full["primary_model_mae_mean"]
    assert q["comparator_mae_mean"] > h["comparator_mae_mean"] > full["comparator_mae_mean"]
    assert q["mean_difference_minutes"] < h["mean_difference_minutes"] < full["mean_difference_minutes"]   # the gap narrows
    tr = R["training_sets"]["primary_expanding_window"]
    assert (tr["rows"], full["training_rows"]) == (preview["primary_expanding_window"]["rows"],) * 2
    assert tr["purged_at_cutoff"] == sum(tr["purged_by_pickup_month"].values()) == tr["purged_by_pickup_month"]["2025-05"]
    assert pcmp["relative_mae_reduction"] < min(reductions)                     # "continues the trend"
    cov6 = R["baseline_fallback_counts"]["route_block_weekend_median"]["route_block_weekend"]
    assert cov6 > roll_res["folds"][-1]["baseline_fallback_counts"]["route_block_weekend"]
    dl = frozen["test_file_download_record"]
    assert re.match(r"\d{4}-\d{2}-\d{2},", dl["downloaded"])

    # ------------------------------------------------ facts
    def comp(key, c, src):
        """Difference, t-interval and date-bootstrap interval of a stored comparison (model minus comparator)."""
        fact(f"j-diff-{key}", sg(c["paired_by_trip"]["mean_difference_minutes"]), f"{src}.paired_by_trip.mean_difference_minutes")
        fact(f"j-ci-{key}", iv(*c["paired_by_trip"]["ci95_minutes"]), f"{src}.paired_by_trip.ci95_minutes")
        fact(f"j-day-ci-{key}", iv(*c["day_cluster_bootstrap"]["difference_ci95_minutes"]), f"{src}.day_cluster_bootstrap.difference_ci95_minutes")

    fact("freeze-date", local_date(frozen["frozen_utc"]), f"{rel(PLAN)}/FROZEN.json: frozen_utc ({frozen['frozen_utc']}), local date")
    fact("final-run-date", local_date(done["completed_utc"]), f"{rel(RUN)}/Completed.json: completed_utc ({done['completed_utc']}), local date")
    day = datetime.strptime(dl["downloaded"][:10], "%Y-%m-%d")              # recorded as a local (CST) date
    fact("june-download-date", f"{day:%B} {day.day}, {day.year}", f"{rel(PLAN)}/FROZEN.json: test_file_download_record.downloaded")
    fact("june-mb", f"{source['bytes'] / 1e6:.1f}", f"{rel(PLAN)}/Test_Source_Record.json: bytes (equal to the download record)")
    fact("j-raw", n0(R["sampling"]["raw"]), f"{RES}: sampling.raw")
    fact("j-eligible", n0(R["sampling"]["valid"]), f"{RES}: sampling.valid")
    fact("j-dates", str(R["test_sample"]["pickup_dates"]), f"{RES}: test_sample.pickup_dates")
    fact("j-zones", str(R["test_sample"]["pickup_zones"]), f"{RES}: test_sample.pickup_zones")
    fact("j-train-n", n0(tr["rows"]), f"{RES}: training_sets.primary_expanding_window.rows")
    fact("j-purged", str(tr["purged_at_cutoff"]), f"{RES}: training_sets.primary_expanding_window.purged_at_cutoff")
    fact("ic-passed", str(sum(c["ok"] is True for c in ic["checks"])), f"{ICO}: checks with ok = true")
    fact("ic-failed", str(sum(c["ok"] is False for c in ic["checks"])), f"{ICO}: checks with ok = false")
    fact("ic-refit", str(len(refit)), f"{ICO}: reproduction.max_abs_difference_vs_stored_predictions (all 0.0)")
    for i, col in [(i, c) for i, c, _ in METHODS] + [(i, c) for i, c, _ in JUNE_EXTRA]:
        fact(f"j-mae-{i.lower()}", f3(met[col]["mae_minutes"]), f"{RES}: metrics.{col}.mae_minutes")
    for i, col in (("b4", "route_block_weekend_median"), ("m3", "boosting_leaves31"), ("m3nm", "no_month")):
        fact(f"j-p90-{i}", f3(met[col]["p90_absolute_error_minutes"]), f"{RES}: metrics.{col}.p90_absolute_error_minutes")
        fact(f"j-mse-{i}", sg(met[col]["mean_signed_error_minutes"]), f"{RES}: metrics.{col}.mean_signed_error_minutes")
    fact("j-red-m3-b4", pc(pcmp["relative_mae_reduction"]), f"{RES}: primary_comparison.relative_mae_reduction")
    comp("m3-b4", pcmp, f"{RES}: primary_comparison")
    fact("j-p-m3-b4", p_is(pcmp["paired_by_trip"]["p_value_two_sided"]), f"{RES}: primary_comparison.paired_by_trip.p_value_two_sided")
    fact("j-day-won", str(pcmp["day_cluster_bootstrap"]["clusters_model_better"]), f"{RES}: primary_comparison.day_cluster_bootstrap.clusters_model_better")
    fact("j-zone-ci-m3-b4", iv(*pcmp["pickup_zone_cluster_bootstrap"]["difference_ci95_minutes"]), f"{RES}: primary_comparison.pickup_zone_cluster_bootstrap.difference_ci95_minutes")
    fact("j-zone-won", str(pcmp["pickup_zone_cluster_bootstrap"]["clusters_model_better"]), f"{RES}: primary_comparison.pickup_zone_cluster_bootstrap.clusters_model_better")
    assert pcmp["day_cluster_bootstrap"]["clusters"] == R["test_sample"]["pickup_dates"] and pcmp["pickup_zone_cluster_bootstrap"]["clusters"] == R["test_sample"]["pickup_zones"]
    fact("j-tb-red-lo", pc(pcmp["trip_bootstrap"]["relative_reduction_ci95"][0]), f"{RES}: primary_comparison.trip_bootstrap.relative_reduction_ci95[0]")
    statement = R["result_statement"]["statement"]
    assert re.fullmatch(r"[A-Za-z0-9 ,.:'()+-]+", statement)                  # nothing to escape for LaTeX
    fact("j-statement", statement, f"{RES}: result_statement.statement (chosen by the script, plan Section 7)")
    fact("j-red-m3-b6", pc(m_b6["relative_mae_reduction"]), f"{RES}: exploratory.pooled_weekly_cycle_baseline.primary_model_vs_pooled_weekly.relative_mae_reduction")
    comp("m3-b6", m_b6, f"{RES}: exploratory.pooled_weekly_cycle_baseline.primary_model_vs_pooled_weekly")
    comp("b6-b4", b6_b4, f"{RES}: exploratory.pooled_weekly_cycle_baseline.pooled_weekly_vs_primary_comparator")
    comp("b6-b2", b6_b2, f"{RES}: exploratory.pooled_weekly_cycle_baseline.pooled_weekly_vs_route_median")
    comp("b5-b4", cyc["cyclical_vs_primary_comparator"], f"{RES}: exploratory.cyclical_baseline.cyclical_vs_primary_comparator")
    fact("dry-mae-b6", f3(dmet["route_median_weekly_factor"]["mae_minutes"]), f"{DRYR}: metrics.route_median_weekly_factor.mae_minutes (May, dry run)")
    fact("dry-mae-b4", f3(dmet["route_block_weekend_median"]["mae_minutes"]), f"{DRYR}: metrics.route_block_weekend_median.mae_minutes (May, dry run)")
    fact("dry-red-m3-b6", pc(dpool["relative_mae_reduction"]), f"{DRYR}: exploratory.pooled_weekly_cycle_baseline.primary_model_vs_pooled_weekly.relative_mae_reduction")
    fact("dry-mse-m3", sg(dmet["boosting_leaves31"]["mean_signed_error_minutes"]), f"{DRYR}: metrics.boosting_leaves31.mean_signed_error_minutes (May, dry run)")
    fact("a-mae-m3", f3(a_b4["mae_model_minutes"]), f"{RES}: exploratory.anchor_january_april_training.booster_vs_baseline.mae_model_minutes")
    fact("a-mae-b4", f3(a_b4["mae_comparator_minutes"]), f"{RES}: exploratory.anchor_january_april_training.booster_vs_baseline.mae_comparator_minutes")
    fact("a-red-m3-b4", pc(a_b4["relative_mae_reduction"]), f"{RES}: exploratory.anchor_january_april_training.booster_vs_baseline.relative_mae_reduction")
    fact("a-ci-m3-b4", iv(*a_b4["paired_by_trip"]["ci95_minutes"]), f"{RES}: exploratory.anchor_january_april_training.booster_vs_baseline.paired_by_trip.ci95_minutes")
    comp("m3-a", m_a, f"{RES}: exploratory.anchor_january_april_training.primary_booster_vs_anchor_booster")
    fact("a-mae-m3nm", f3(am["mae_comparator_minutes"]), f"{RES}: exploratory.month_input_january_april_training.anchor_booster_vs_anchor_no_month.mae_comparator_minutes")
    comp("a-month", am, f"{RES}: exploratory.month_input_january_april_training.anchor_booster_vs_anchor_no_month")
    comp("month", mcmp, f"{RES}: secondary_month_comparison")
    fact("j-p-month", p_is(mcmp["paired_by_trip"]["p_value_two_sided"]), f"{RES}: secondary_month_comparison.paired_by_trip.p_value_two_sided")
    assert re.fullmatch(r"[A-Za-z0-9 ,.:'()+-]+", rd["statement"])
    fact("j-month-statement", rd["statement"], f"{RES}: secondary_month_comparison.reading.statement (chosen by the script, plan Section 6.3)")
    fact("j-month-val", str(diag["test_month_value"]), f"{RES}: exploratory.month_feature_diagnostic.test_month_value")
    fact("j-month-latest", str(diag["latest_training_month_value"]), f"{RES}: exploratory.month_feature_diagnostic.latest_training_month_value")
    m2 = R["comparisons_with_primary_model"]["boosting_leaves15"]
    comp("m3-m2", m2, f"{RES}: comparisons_with_primary_model.boosting_leaves15")
    fact("j-n-pairs", str(len(tt_rows)), f"{RES}: pairwise_paired_t_tests_holm (pairs)")
    fact("j-n-sig", str(sum(r["significantly_better"] is not None for r in tt_rows)), f"{RES}: pairwise_paired_t_tests_holm.significantly_better")
    b23 = next(r for r in tt_rows if (r["model_a"], r["model_b"]) == ("route_median", "route_hour_median"))
    fact("j-diff-b3-b2", sg(-b23["mean_difference_a_minus_b_minutes"]), f"{RES}: pairwise_paired_t_tests_holm[route_median, route_hour_median] (sign reversed: B3 minus B2)")
    fact("j-ci-b3-b2", iv(-b23["ci95_minutes"][1], -b23["ci95_minutes"][0]), f"{RES}: pairwise_paired_t_tests_holm[route_median, route_hour_median].ci95_minutes (reversed)")
    fact("j-holm-b3-b2", pfmt(b23["holm_adjusted_p_value"]), f"{RES}: pairwise_paired_t_tests_holm[route_median, route_hour_median].holm_adjusted_p_value")
    b24 = next(r for r in t2 if (r["model_a"], r["model_b"]) == ("route_median", "route_block_weekend_median"))
    fact("j-days-b4-b2", str(b24["dates_b_lower"]), f"{RES}: pairwise_table2_method_robustness[route_median, route_block_weekend_median].dates_b_lower")
    fact("j-signp-b4-b2", pfmt(b24["sign_test_p_holm"]), f"{RES}: pairwise_table2_method_robustness[route_median, route_block_weekend_median].sign_test_p_holm")
    fact("j-hours-m3-lower", str(int((hm6["boosting_leaves31"] < hm6["route_block_weekend_median"]).sum())), f"{GM6}: hours with boosting_leaves31 below route_block_weekend_median")
    for g, k in (("1-4", "14"), ("unseen", "0")):
        for c, short in (("route_block_weekend_median", "b4"), ("boosting_leaves31", "m3")):
            fact(f"j-sup-{k}-{short}", f3(sup6[(g, c)]), f"{GM6}: route_support {g}, {c}")
    for c in ("no_destination", "no_origin", "zones_only"):
        fact(f"j-feat-{c.replace('_', '-')}-mae", f3(met[c]["mae_minutes"]), f"{RES}: metrics.{c}.mae_minutes")
    fact("j-cov-rbw", n0(cov6), f"{RES}: baseline_fallback_counts.route_block_weekend_median.route_block_weekend")
    fact("j-b5-hw", n0(hw), f"{RES}: exploratory.cyclical_baseline.fallback_counts.route_hour_of_week")
    fact("j-b5-same", n0(len(tp) - hw), f"{RES}: test_sample.rows minus exploratory.cyclical_baseline.fallback_counts.route_hour_of_week")
    fact("j-b5-same-pct", pc((len(tp) - hw) / len(tp)), f"{RES}: share of the test trips outside the hour-of-week level")
    fact("thr-b5", str(cyc_thr), f"{RES}: exploratory.cyclical_baseline.definition")
    fact("j-slots", str(fe["slots"]), f"{RES}: exploratory.pooled_weekly_cycle_baseline.factor_estimation.slots")
    fact("j-slot-min", str(fe["training_trips_per_slot"]["min"]), f"{RES}: exploratory.pooled_weekly_cycle_baseline.factor_estimation.training_trips_per_slot.min")
    fact("j-factor-min", f3(fe["factor_min"]), f"{RES}: exploratory.pooled_weekly_cycle_baseline.factor_estimation.factor_min")
    fact("j-factor-max", f3(fe["factor_max"]), f"{RES}: exploratory.pooled_weekly_cycle_baseline.factor_estimation.factor_max")
    fact("tp-routes", n0(preview["primary_training_distinct_routes"]), f"{PREV}: primary_training_distinct_routes")
    fact("tp-route-median", f"{preview['primary_training_trips_per_route']['median']:g}", f"{PREV}: primary_training_trips_per_route.median")
    fact("tp-hours", n0(preview["primary_training_calendar_hours"]), f"{PREV}: primary_training_calendar_hours")
    fact("tp-cells", n0(preview["primary_training_route_hour_of_week_cells"]), f"{PREV}: primary_training_route_hour_of_week_cells")
    fact("tp-cells-10", n0(preview["primary_training_route_hour_of_week_cells_with_at_least_10_trips"]), f"{PREV}: primary_training_route_hour_of_week_cells_with_at_least_10_trips")
    fact("j-lc-runs", str(q["runs"]), f"{RES}: exploratory.learning_curve.rows[1/4].runs")
    for r, k in ((q, "q"), (h, "h")):
        fact(f"j-lc-{k}-n", n0(r["training_rows"]), f"{RES}: exploratory.learning_curve.rows[{r['fraction']}].training_rows")
        fact(f"j-lc-{k}-m3", f3(r["primary_model_mae_mean"]), f"{RES}: exploratory.learning_curve.rows[{r['fraction']}].primary_model_mae_mean")
        fact(f"j-lc-{k}-b4", f3(r["comparator_mae_mean"]), f"{RES}: exploratory.learning_curve.rows[{r['fraction']}].comparator_mae_mean")
    for r, k in ((q, "q"), (h, "h"), (full, "f")):
        fact(f"j-gap-{k}", f3(-r["mean_difference_minutes"]), f"{RES}: exploratory.learning_curve.rows[{r['fraction']}].mean_difference_minutes (sign reversed: M3's advantage)")
    spread = {r["fraction"]: r["primary_model_mae_max"] - r["primary_model_mae_min"] for r in (q, h)}
    assert spread["1/4"] >= spread["1/2"]                                       # "up to ... (with a quarter of the trips; F3)"
    fact("j-lc-spread", f3(max(spread.values())),
         f"{RES}: exploratory.learning_curve, largest primary_model_mae_max - primary_model_mae_min (the 1/4 subsets)")
    # Section 4.2: "so any effect is small in either direction" -- both ends of the month t-interval lie within 1% of M3's MAE
    assert max(abs(v) for v in mcmp["paired_by_trip"]["ci95_minutes"]) < 0.01 * met["boosting_leaves31"]["mae_minutes"]

    # ------------------------------------------------ Table 6: all methods on June
    cmp6 = {c: R["comparisons_with_primary_model"][c] for c in names if c != "boosting_leaves31"}
    cmp6.update({"route_hour_of_week_median": cyc["primary_model_vs_cyclical"], "route_median_weekly_factor": m_b6, "no_month": mcmp})
    for c, v in cmp6.items():
        assert (v["model"], v["comparator"]) == ("boosting_leaves31", c)
    rows = [r"\renewcommand{\tablefont}{\footnotesize}\setlength{\tabcolsep}{4pt}%", r"\begin{tabular}{@{}llrrrrrll@{}}", r"\toprule",
            r"ID & Method & MAE & P90 & Peak & Off-peak & \makecell[rb]{Mean signed\\error} & \makecell[lb]{M3 $-$ method\\{}[95\% $t$-interval]} & \makecell[lb]{95\% date-\\bootstrap interval} \\",
            r"\midrule"]
    for i, col, name in METHODS + [("--", "", "")] + JUNE_EXTRA:
        if i == "--":
            rows.append(r"\midrule")
            continue
        vals = [f3(met[col][k]) for k in ("mae_minutes", "p90_absolute_error_minutes", "peak_mae_minutes", "offpeak_mae_minutes")]
        vals.append(sg(met[col]["mean_signed_error_minutes"]))
        if col == "boosting_leaves31":                    # bold row: the signed error as bold text, not math
            vals[-1] = vals[-1].replace("$-", r"\textminus{}").replace("$+", "+").replace("$", "")
            label, name, vals, cmp, day = r"\textbf{M3}", r"\textbf{" + name + "}", [r"\textbf{" + v + "}" for v in vals], "--", "--"
        else:
            label = "" if i == "M3nm" else i
            v = cmp6[col]
            cmp = f"{sg(v['paired_by_trip']['mean_difference_minutes'])} {iv(*v['paired_by_trip']['ci95_minutes'])}"
            day = iv(*v["day_cluster_bootstrap"]["difference_ci95_minutes"])
        rows.append(f"{label} & {name} & " + " & ".join(vals) + f" & {cmp} & {day} \\\\")
    rows += [r"\bottomrule", r"\end{tabular}"]
    write("tab_june.tex", rows)

    # ------------------------------------------------ Table 7: the three points of the staff feedback on June
    def frow(point, label, c):
        return (f"{point} & {label} & {f3(c['mae_model_minutes'])} & {f3(c['mae_comparator_minutes'])} & "
                f"{sg(c['paired_by_trip']['mean_difference_minutes'])} {iv(*c['paired_by_trip']['ci95_minutes'])} & "
                f"{iv(*c['day_cluster_bootstrap']['difference_ci95_minutes'])} \\\\")
    rows = [r"\setlength{\tabcolsep}{5pt}%", r"\begin{tabular}{@{}llrrll@{}}", r"\toprule",
            r"Point & Comparison, A $-$ B & MAE A & MAE B & A $-$ B [95\% $t$-interval] & 95\% date-bootstrap interval \\", r"\midrule",
            frow("F1", "M3 $-$ M3 without month (pre-specified)", mcmp),
            frow("F1", "The same, both fitted on January--April", am),
            r"\midrule",
            frow("F2", "B5 $-$ B4", cyc["cyclical_vs_primary_comparator"]),
            frow("F2", "B6 $-$ B2", b6_b2),
            frow("F2", "B6 $-$ B4", b6_b4),
            frow("F2", "M3 $-$ B6", m_b6),
            r"\bottomrule", r"\end{tabular}", r"", r"\medskip",
            r"\setlength{\tabcolsep}{5pt}%", r"\begin{tabular}{@{}llrlll@{}}", r"\toprule",
            r"Point & Training set & Trips & M3 MAE, mean [min, max] & B4 MAE, mean [min, max] & M3 $-$ B4 \\", r"\midrule"]
    for r, label in ((q, "A quarter of January--May"), (h, "A half of January--May"), (full, "All of January--May")):
        if r["runs"] > 1:
            m3c = f"{f3(r['primary_model_mae_mean'])} [{f3(r['primary_model_mae_min'])}, {f3(r['primary_model_mae_max'])}]"
            b4c = f"{f3(r['comparator_mae_mean'])} [{f3(r['comparator_mae_min'])}, {f3(r['comparator_mae_max'])}]"
        else:
            m3c, b4c = f3(r["primary_model_mae_mean"]), f3(r["comparator_mae_mean"])
        rows.append(f"F3 & {label} & {n0(r['training_rows'])} & {m3c} & {b4c} & {sg(r['mean_difference_minutes'])} \\\\")
    rows += [r"\bottomrule", r"\end{tabular}"]
    write("tab_feedback.tex", rows)


def demo(F, *, june_n, thr):
    """Section 5: the demo's own verification and its two example trips. The refit must match the training set and the
    stored June predictions of the final run, and each example must be a row of final_run/Test_Predictions.parquet
    (whose SHA-256 was checked against final_run/Completed.json). Nothing is fitted here."""
    rows = [(rel(DEMO / name), sha(DEMO / name), "no earlier hash recorded; content checked against the final run")
            for name in ("Verification.json", "Demo_Examples.json")]
    ver = json.loads((DEMO / "Verification.json").read_text())
    exs = json.loads((DEMO / "Demo_Examples.json").read_text())["examples"]
    R, tp = F["results"], F["tp"]
    VER, EXS = f"{rel(DEMO)}/Verification.json", f"{rel(DEMO)}/Demo_Examples.json"
    # the demo refits M3 on the training set of the final run and reproduces every stored June prediction
    assert ver["training_rows"] == ver["expected_training_rows_frozen_plan"] == R["training_sets"]["primary_expanding_window"]["rows"]
    assert f"{ver['june_trips_compared']:,}" == june_n == f"{len(tp):,}"
    assert ver["identical_predictions"] is True and ver["max_abs_difference_minutes"] == 0.0
    assert ver["route_support_equals_stored_training_route_count"] is True
    assert ver["stored_file"] == f"{RUN.relative_to(FINAL).as_posix()}/Test_Predictions.parquet"
    fact("demo-fit-s", f"{ver['fit_seconds']:.1f}", f"{VER}: fit_seconds (one refit on the development computer, {ver['checked'][:10]})")
    days = dict(zip(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                    ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]))
    for key, short in (("A_busy_route_weekday_17h", "a"), ("B_low_support_route_1_to_4_trips", "b")):
        e, src = exs[key], f"{EXS}: examples.{key}"
        when = pd.Timestamp(e["pickup_time"])
        (frm, pu), (to, do) = (re.fullmatch(r"(.+) \((\d+)\)", e[z]).groups() for z in ("pickup_zone", "dropoff_zone"))
        row = tp[(tp["tpep_pickup_datetime"] == when) & (tp["PULocationID"] == int(pu)) & (tp["DOLocationID"] == int(do))]
        assert len(row) == 1, key
        r = row.iloc[0]
        assert list(days)[when.weekday()] == e["weekday"] and int(r["weekday"]) == when.weekday() and int(r["hour"]) == when.hour
        assert int(r["training_route_count"]) == e["route_training_trips"] and str(r["baseline_level"]) == e["b4_fallback_level"]
        for col, field in (("duration_minutes", "actual_minutes"), ("boosting_leaves31", "m3_minutes"),
                           ("route_block_weekend_median", "b4_minutes")):
            assert round(float(r[col]), 1) == e[field], (key, col)
        fact(f"demo-{short}-when", f"{days[e['weekday']]}, {when:%B} {when.day}, {when.year}, at {when:%H:%M}",
             f"{src}.pickup_time ({e['pickup_time']}) and weekday")
        fact(f"demo-{short}-from", frm, f"{src}.pickup_zone")
        fact(f"demo-{short}-to", to, f"{src}.dropoff_zone")
        fact(f"demo-{short}-support", n0(e["route_training_trips"]), f"{src}.route_training_trips")
        fact(f"demo-{short}-actual", f"{e['actual_minutes']:.1f}", f"{src}.actual_minutes")
        fact(f"demo-{short}-m3", f"{e['m3_minutes']:.1f}", f"{src}.m3_minutes")
        fact(f"demo-{short}-b4", f"{e['b4_minutes']:.1f}", f"{src}.b4_minutes")
    # "a busy pair" and "flagged as low support": the warning threshold separates the two examples
    a, b = exs["A_busy_route_weekday_17h"], exs["B_low_support_route_1_to_4_trips"]
    assert a["route_training_trips"] >= thr["route"] > b["route_training_trips"] == 1
    assert b["b4_fallback_level"] == "global"                     # "B4 falls back to the global median"
    return rows


def make_figure(folds, hm, lc):
    plt.rcParams.update({
        "font.family": "serif", "font.serif": ["Times New Roman", "Times", "STIXGeneral"], "mathtext.fontset": "stix",
        "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
        "legend.fontsize": 8, "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
        "axes.edgecolor": "#333333", "xtick.color": "#333333", "ytick.color": "#333333", "axes.labelcolor": INK,
        "text.color": INK, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2.5,
        "ytick.major.size": 2.5, "pdf.fonttype": 42, "ps.fonttype": 42, "axes.titlelocation": "left",
        "axes.titleweight": "bold", "axes.titlepad": 4})
    fig = plt.figure(figsize=(7.0, 2.2), layout="constrained")
    gs = fig.add_gridspec(1, 3, width_ratios=[1.0, 1.8, 0.95])
    ax = [fig.add_subplot(gs[0, i]) for i in range(3)]
    for a in ax:
        a.grid(axis="y", color="#e3e3e0", linewidth=0.6)
        a.set_axisbelow(True)
    style = dict(linewidth=1.4, markersize=3.6, marker="o", markeredgecolor="white", markeredgewidth=0.6)
    # (a) rolling-origin folds
    x = np.arange(len(folds))
    base = [f["baseline_mae_minutes"] for f in folds]
    model = [f["model_mae_minutes"] for f in folds]
    ax[0].plot(x, base, color=ORANGE, label="B4 route + block + weekend median", **style)
    ax[0].plot(x, model, color=BLUE, label="M3 boosting (final model)", **style)
    ax[0].set_xticks(x, [MONTH[int(f["validation_month"][-2:])][:3] for f in folds])
    ax[0].set_xlim(-0.4, len(folds) - 0.6)
    ax[0].set_ylim(min(model) - 0.3, max(base) + 0.3)
    ax[0].set_xlabel("Validation month (2025)")
    ax[0].set_ylabel("MAE (minutes)")
    ax[0].set_title("(a) Rolling-origin folds")
    # (b) May MAE by pickup hour
    ax[1].plot(hm.index, hm["route_block_weekend_median"], color=ORANGE, **{**style, "markersize": 3.0})
    ax[1].plot(hm.index, hm["boosting_leaves31"], color=BLUE, **{**style, "markersize": 3.0})
    ax[1].set_xticks(range(0, 24, 3))
    ax[1].set_xlim(-0.6, 23.6)
    ax[1].set_xlabel("Pickup hour")
    ax[1].set_ylabel("MAE (minutes)")
    ax[1].set_title("(b) May validation by pickup hour")
    # (c) training size
    xs = [v["training_n"] / 1000 for v in lc]
    ys = [v["mean_mae"] for v in lc]
    ax[2].plot(xs, ys, color=BLUE, **style)
    rep = [v for v in lc if v["runs"] > 1]          # the 100,000-trip point is a single fit and has no range
    ax[2].errorbar([v["training_n"] / 1000 for v in rep], [v["mean_mae"] for v in rep],
                   yerr=[[v["mean_mae"] - v["min_mae"] for v in rep], [v["max_mae"] - v["mean_mae"] for v in rep]],
                   fmt="none", ecolor=BLUE, capsize=2.5, elinewidth=0.9)
    ax[2].set_xticks(xs, [f"{int(v)}" for v in xs])
    ax[2].set_xlim(15, 110)
    ax[2].set_xlabel("Training trips (thousands)")
    ax[2].set_ylabel("May MAE (minutes)")
    ax[2].set_title("(c) M3 by training size")
    handles, labels = ax[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=2, frameon=False, handlelength=2.2, columnspacing=2.0)
    fig.savefig(FIGURE)
    plt.close(fig)


def write_sources(hashes):
    L = ["Sources of the numbers in report.pdf (CS441 final project report, version of December 8, 2026)",
         "",
         "All paths are relative to the CS441 course folder. Every table, the figure and every number in the text",
         "are written by build_report_draft.py from the files below. No number in report.tex is typed by hand except",
         "the method names (B1-B6, M1-M3), the names of the staff feedback points (F1-F3), of the experiments (E1-E6)",
         "and of the robustness checks (R1, R2), the metric name P90, the years 2025 and 2026 and the 95% interval",
         "level; 'python3 -I -B build_report_draft.py --check' lists any other digit in the text. Re-run the script",
         "to refresh this file.",
         "",
         "1. Input files (SHA-256 checked against the hash recorded by the run that wrote them)",
         "   The June 2025 trip file (final_test_data_2026-11-21/) and its copy (final_2026-11-21/plan/test_data/) are",
         "   not opened; their size and SHA-256 come from FROZEN.json and Test_Source_Record.json."]
    L += [f"   {p}\n      {h}  ({note})" for p, h, note in hashes]
    L += ["",
          "2. Tables and figure",
          "   Table 1 (generated/tab_data.tex): monthly raw, eligible and sample counts",
          "      Final_Project/taxi/development/development_summary.json: filters_by_month; eligible share = valid/raw;",
          "      June row: Final_Project/final_2026-11-21/plan/final_run/Results.json: sampling (raw, valid, sample),",
          "      written by the final run (the raw and eligible counts were not recomputed by the independent check,",
          "      which would have had to read the June file again).",
          "   Table 2 (generated/tab_may.tex): May validation, seven methods",
          "      MAE, P90, peak and off-peak MAE: Final_Project/taxi/contrasts_2026-10-25/summary.json: metrics",
          "      (recomputed from validation_predictions.parquet and equal to the stored values);",
          "      M3 - method and 95% interval: paired date bootstrap computed here from",
          "      contrasts_2026-10-25/validation_predictions.parquet; for B2, B3 and B4 the intervals equal",
          "      summary.json: comparisons; for B1, M1 and M2 they are new (generated/pairwise_tests_may.csv).",
          f"      'Significantly better than': Holm-adjusted bootstrap p < {ALPHA} over the {F('n-pairs')} pairs; dagger = the",
          "      exact sign test over dates is not significant after Holm (generated/pairwise_tests_may.csv, new).",
          "   Table 3 (generated/tab_rolling.tex): rolling-origin folds",
          "      Final_Project/taxi/rolling_validation_2026-11-09/Results.json: folds[] (training_trips,",
          "      training_labels_purged_at_cutoff, baseline_mae_minutes, model_mae_minutes, relative_mae_reduction,",
          "      difference_model_minus_baseline_minutes, paired_date_bootstrap_95_minutes; intervals recomputed and",
          "      equal); dates with lower M3 MAE: new, from Fold_Predictions.parquet (generated/rolling_date_signs.csv).",
          "   Table 4 (generated/tab_design_a.tex): feature controls",
          "      contrasts_2026-10-25/summary.json: metrics.<control>.mae_minutes and comparisons.<control>",
          "      (difference_full_minus_comparator_minutes, paired_day_bootstrap_95).",
          "   Training size (Figure 1c and Section 4.1, E3; no table)",
          "      contrasts_2026-10-25/summary.json: learning_curve (training_n, runs, mean_mae, min_mae, max_mae).",
          "   Table 5 (generated/tab_support.tex): route support",
          "      contrasts_2026-10-25/group_metrics.csv: dimension = route_support (n, mae_minutes by model).",
          "   Table 6 (generated/tab_june.tex, in box E5): June 2025 test, the seven methods, B5, B6, M3 without month",
          "      Final_Project/final_2026-11-21/plan/final_run/Results.json: metrics.<model> (mae, p90, peak, off-peak,",
          "      mean signed error); M3 - method: comparisons_with_primary_model.<model> for B1-B4, M1, M2,",
          "      exploratory.cyclical_baseline.primary_model_vs_cyclical (B5),",
          "      exploratory.pooled_weekly_cycle_baseline.primary_model_vs_pooled_weekly (B6) and",
          "      secondary_month_comparison (M3 without month): paired_by_trip (mean, ci95) and",
          "      day_cluster_bootstrap.difference_ci95_minutes.",
          "   Table 7 (generated/tab_feedback.tex, E6): the staff feedback points on June",
          "      Results.json: secondary_month_comparison (F1, pre-specified),",
          "      exploratory.month_input_january_april_training.anchor_booster_vs_anchor_no_month (F1, January-April),",
          "      exploratory.cyclical_baseline.cyclical_vs_primary_comparator (B5 - B4),",
          "      exploratory.pooled_weekly_cycle_baseline (B6 - B2, B6 - B4, M3 - B6) and exploratory.learning_curve.rows",
          "      (F3: training_rows, means, minima and maxima over the three subsample seeds, mean_difference_minutes).",
          "   Figure 1 (fig_validation.pdf)",
          "      (a) rolling_validation_2026-11-09/Results.json: folds[].baseline_mae_minutes and model_mae_minutes;",
          "      (b) contrasts_2026-10-25/group_metrics.csv: dimension = hour, route_block_weekend_median and",
          "          boosting_leaves31;",
          "      (c) contrasts_2026-10-25/summary.json: learning_curve (mean, min and max over the subsample seeds).",
          ""]
    tex_path = HERE / "report.tex"
    used = set(re.findall(r"\\fact\{([^}]*)\}", tex_path.read_text())) if tex_path.exists() else set(FACTS)
    for title, keys in (("3. Numbers in the text of report.tex (\\fact{key}; generated/facts.tex, generated/facts.json)",
                         [k for k in FACTS if k in used]),
                        ("   Further numbers kept in generated/facts.tex (shown only in the tables, or available for revision)",
                         [k for k in FACTS if k not in used])):
        L.append(title)
        L += [f"   {k:<24} {FACTS[k]['text']:<28} {FACTS[k]['source']}" for k in keys]
        L.append("")
    L += ["4. Computed for this report (new statistics; no model was refitted)",
          f"   generated/pairwise_tests_may.csv: all {F('n-pairs')} pairs of B1-B4, M1-M3 on the {F('valid-n')} May trips: mean",
          f"      difference of absolute errors, 95% paired date-bootstrap interval ({F('may-dates')} dates, {F('draws')} draws,",
          f"      seed {F('boot-seed')}, the draws of run_contrasts.py), two-sided bootstrap p = 2(k+1)/(B+1), exact",
          f"      two-sided sign test over dates, Holm adjustment of both over the {F('n-pairs')} pairs.",
          "   generated/rolling_date_signs.csv: for each rolling fold, the dates on which M3 or B4 has the lower",
          "      daily MAE and the exact two-sided sign-test p-value.",
          "   Derived arithmetic: eligible shares and totals of Table 1, download sizes in MB, the share of May trips",
          "      in the most specific B4 cell, the largest learning-curve range (May and June), the hour summaries of",
          "      Figure 1b, the June trips outside B5's hour-of-week level (test rows minus that level's count) and",
          "      their share, the signs reversed for 'B3 minus B2' and for M3's advantage in the June learning curve,",
          "      and the local (CST) dates of the freeze, the download and the final run.",
          "   June: nothing new is computed. Before use, build_report_draft.py recomputes from",
          "      final_run/Test_Predictions.parquet the metrics of all 28 prediction columns, the paired t-tests and the",
          "      date- and zone-cluster bootstraps of the 19 stored comparisons, both pairwise families and all rows of",
          "      Group_Metrics.csv, and requires them to equal Results.json and the independent check",
          "      (independent_check_output.json), which also covers the trip bootstrap and the 13 refitted models.",
          "",
          "5. Interval level and test level",
          "   95% intervals: as stored (summary.json paired_day_bootstrap_95; Results.json paired_date_bootstrap_95;",
          "   final_run/Results.json ci95_minutes and difference_ci95_minutes).",
          f"   {F('alpha-fw')} familywise level of the Holm adjustment: chosen for this report (ALPHA in build_report_draft.py);",
          "   the frozen plan uses the same level (ALPHA in run_final_evaluation.py)."]
    SOURCES.write_text("\n".join(L) + "\n")


def F(key):
    return FACTS[key]["text"]


def check():
    """After compiling: every \\fact used is defined; list digits typed outside \\fact; scan the LaTeX log."""
    tex = (HERE / "report.tex").read_text()
    facts = json.loads((OUT / "facts.json").read_text())
    body = tex.split(r"\begin{document}", 1)[1]
    body = "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in body.splitlines())
    used = re.findall(r"\\fact\{([^}]*)\}", body)
    missing = sorted(set(used) - set(facts))
    text = re.sub(r"\\fact\{[^}]*\}", "", body)
    text = re.sub(r"\\(?:ref|label|input|includegraphics|href|url|eqref|cite)\*?(?:\[[^]]*\])?\{[^}]*\}", "", text)
    text = re.sub(r"\\begin\{(?:tabular|tabularx|tcolorbox|placeholder|resultbox|minipage)\}(?:\[[^]]*\])?(?:\{[^}]*\})*", "", text)
    text = re.sub(r"\d*\.?\d+\s*(?:pt|em|ex|in|cm|mm)\b|\d*\.?\d+\\(?:textwidth|linewidth|columnwidth)", "", text)
    text = re.sub(r"\\\\\[[^]]*\]", "", text)
    text = re.sub(r"SHA-256|90th|\bP90\b|\[\\arabic\*\]|CS441|jinwuhu2|\bE[1-6]\b|\bF[1-3]\b|\bR[12]\b|~?\[[1-3]\]", "", text)   # names
    text = re.sub(r"\\fontsize\{[^}]*\}\{[^}]*\}", "", text)
    allowed = re.compile(r"^(?:B[1-6]|M[1-3]|2025|2026|95)$")
    stray = []
    for mt in re.finditer(r"[A-Z]?\d[\d,.]*", text):
        token = mt.group(0).rstrip(".,")
        if not allowed.match(token):
            stray.append(text[max(0, mt.start() - 30): mt.end() + 15].replace("\n", " "))
    log = (HERE / "report.log").read_text(errors="replace") if (HERE / "report.log").exists() else ""
    problems = re.findall(r"(?:Undefined fact|LaTeX Warning: (?:Reference|Citation)[^\n]*|Overfull \\[hv]box[^\n]*)", log)
    print(f"facts used: {len(set(used))}, defined: {len(facts)}, missing: {missing or 'none'}")
    print(f"unused facts: {sorted(set(facts) - set(used)) or 'none'}")
    print("digits typed outside \\fact (review each):" if stray else "digits typed outside \\fact: none")
    for s in stray:
        print("   ..." + s + "...")
    print("log problems:" if problems else "log problems: none")
    for p in problems:
        print("   " + p)
    return 1 if missing else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="check report.tex and report.log instead of building")
    args = parser.parse_args()
    sys.exit(check() if args.check else build())
