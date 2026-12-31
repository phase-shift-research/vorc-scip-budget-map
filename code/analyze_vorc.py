import csv
import json
import math
import statistics
from decimal import Decimal
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "miplib_results.csv"
OUT_DIR = ROOT / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)

RESCUED_5 = {"n5-3", "neos-860300", "ns1830653", "piperout-08", "piperout-27"}
OK_STATUSES = {"OK", "OK_INFEAS"}

def to_ms(s):
    return int((Decimal(s.strip()) * Decimal(1000)).to_integral_exact())

def load_rows():
    with open(CSV_PATH, encoding="utf-8") as f:
        return list(csv.DictReader(f))

def build_records(raw, scenario="raw", scip_chk_scale=1.0, rescue_chk_sec=420.0):
    # Returns dict tool -> list of (total_ms, size_bytes, instance)
    recs = {"vorc": [], "scip": []}
    for r in raw:
        tool = r["tool"].strip()
        inst = r["instance"].strip()
        st = r["status"].strip()
        chk = r["chk_result"].strip()
        st_ms = to_ms(r["solve_time"])
        ck_ms = to_ms(r["chk_time"])
        sz = int(r["cert_size_bytes"].strip())

        if tool == "vorc":
            if st in OK_STATUSES and chk == "PASS":
                recs["vorc"].append((st_ms + ck_ms, sz, inst))
        elif tool == "scip":
            if st in OK_STATUSES and chk == "PASS":
                eff_ck = int(round(ck_ms * scip_chk_scale))
                recs["scip"].append((st_ms + eff_ck, sz, inst))
            elif scenario == "rescued" and st in OK_STATUSES and chk == "CHK_TIMEOUT" and inst in RESCUED_5:
                eff_ck = int(round(rescue_chk_sec * 1000 * scip_chk_scale))
                recs["scip"].append((st_ms + eff_ck, sz, inst))
    return recs

def grid_eval_impl_a(recs):
    # Impl A: naive full scan over all unique (time_ms, size_bytes) boundaries
    ts = sorted({x[0] for t in recs for x in recs[t]})
    ss = sorted({x[1] for t in recs for x in recs[t]})
    ts_ext = ts + [10**12]  # infinity sentinel
    ss_ext = ss + [10**15]
    v_win = s_win = tie = 0
    cells = []
    for t_lim in ts_ext:
        for s_lim in ss_ext:
            vc = sum(1 for tm, sz, _ in recs["vorc"] if tm <= t_lim and sz <= s_lim)
            sc = sum(1 for tm, sz, _ in recs["scip"] if tm <= t_lim and sz <= s_lim)
            if vc > sc:
                v_win += 1
                w = "vorc"
            elif sc > vc:
                s_win += 1
                w = "scip"
            else:
                tie += 1
                w = "tie"
            cells.append((t_lim, s_lim, vc, sc, w))
    return ts_ext, ss_ext, v_win, s_win, tie, cells

def grid_eval_impl_b(recs, ts_ext, ss_ext):
    # Impl B: event-sorted sweep line cumulative counts (independent algorithm)
    def count_matrix(items):
        # Map each item to its smallest boundary index
        t_idx = {v: i for i, v in enumerate(ts_ext)}
        s_idx = {v: i for i, v in enumerate(ss_ext)}
        nt, ns = len(ts_ext), len(ss_ext)
        grid = [[0] * ns for _ in range(nt)]
        for tm, sz, _ in items:
            grid[t_idx[tm]][s_idx[sz]] += 1
        # 2D prefix sums
        for i in range(nt):
            row = grid[i]
            for j in range(1, ns):
                row[j] += row[j - 1]
        for i in range(1, nt):
            prev = grid[i - 1]
            row = grid[i]
            for j in range(ns):
                row[j] += prev[j]
        return grid

    gv = count_matrix(recs["vorc"])
    gs = count_matrix(recs["scip"])
    v_win = s_win = tie = 0
    mismatches = 0
    out = []
    for i, t_lim in enumerate(ts_ext):
        for j, s_lim in enumerate(ss_ext):
            vc, sc = gv[i][j], gs[i][j]
            if vc > sc:
                v_win += 1
                w = "vorc"
            elif sc > vc:
                s_win += 1
                w = "scip"
            else:
                tie += 1
                w = "tie"
            out.append((t_lim, s_lim, vc, sc, w))
    return v_win, s_win, tie, out

def log_area_fractions(ts_ext, ss_ext, cells, t_max=3600_000, s_max=10_000_000_000):
    # Compute log-space area fraction over [min_t, t_max] x [min_s, s_max]
    # Use piecewise constant grid on breakpoints clipped to [t_min, t_max] and [s_min, s_max]
    t_pts = sorted(set([ts_ext[0]] + [t for t in ts_ext if t <= t_max] + [t_max]))
    s_pts = sorted(set([ss_ext[0]] + [s for s in ss_ext if s <= s_max] + [s_max]))
    cell_map = {(t, s): w for t, s, _, _, w in cells}
    # For any interval [t0, t1) x [s0, s1), the count equals the count at largest breakpoint <= t0, s0
    def lookup(t0, s0):
        tb = max(t for t in ts_ext if t <= t0)
        sb = max(s for s in ss_ext if s <= s0)
        return cell_map[(tb, sb)]

    areas = {"vorc": 0.0, "scip": 0.0, "tie": 0.0}
    total = 0.0
    for i in range(len(t_pts) - 1):
        dt = math.log10(t_pts[i + 1]) - math.log10(t_pts[i])
        for j in range(len(s_pts) - 1):
            ds = math.log10(s_pts[j + 1]) - math.log10(s_pts[j])
            a = dt * ds
            if a <= 0:
                continue
            w = lookup(t_pts[i], s_pts[j])
            areas[w] += a
            total += a
    return {k: v / total if total > 0 else 0.0 for k, v in areas.items()}

def main():
    raw = load_rows()
    assert len(raw) == 446, f"Expected 446 rows, got {len(raw)}"

    # Basic paper reconciliation
    vorc_rows = [r for r in raw if r["tool"] == "vorc"]
    scip_rows = [r for r in raw if r["tool"] == "scip"]
    rescued_details = []
    for r in scip_rows:
        if r["instance"] in RESCUED_5:
            rescued_details.append({
                "instance": r["instance"],
                "status": r["status"],
                "chk_result": r["chk_result"],
                "solve_time_s": float(r["solve_time"]),
                "chk_time_s": float(r["chk_time"]),
                "cert_size_bytes": int(r["cert_size_bytes"]),
                "cert_size_gb": int(r["cert_size_bytes"]) / 1e9,
            })

    reconcile = {
        "n_rows": len(raw),
        "n_instances": len({r["instance"] for r in raw}),
        "vorc_status_ok": sum(1 for r in vorc_rows if r["status"] in OK_STATUSES),
        "vorc_chk_pass": sum(1 for r in vorc_rows if r["status"] in OK_STATUSES and r["chk_result"] == "PASS"),
        "scip_status_ok": sum(1 for r in scip_rows if r["status"] in OK_STATUSES),
        "scip_chk_pass": sum(1 for r in scip_rows if r["status"] in OK_STATUSES and r["chk_result"] == "PASS"),
        "scip_chk_timeout_ok": sum(1 for r in scip_rows if r["status"] in OK_STATUSES and r["chk_result"] == "CHK_TIMEOUT"),
        "rescued_5_details": rescued_details,
    }

    # Check common 7 instances size ratios & all size stats
    vorc_ok_sizes = sorted(int(r["cert_size_bytes"]) for r in vorc_rows if r["status"] in OK_STATUSES and r["chk_result"] == "PASS")
    scip_ok_sizes = sorted(int(r["cert_size_bytes"]) for r in scip_rows if r["status"] in OK_STATUSES and r["chk_result"] == "PASS")
    reconcile["vorc_max_cert_bytes"] = max(vorc_ok_sizes)
    reconcile["scip_max_cert_bytes"] = max(scip_ok_sizes)
    reconcile["vorc_median_cert_bytes"] = statistics.median(vorc_ok_sizes)
    reconcile["scip_median_cert_bytes"] = statistics.median(scip_ok_sizes)
    reconcile["scip_pass_under_vorc_max"] = sum(1 for x in scip_ok_sizes if x <= max(vorc_ok_sizes))

    # Scenarios to test
    scenarios = [
        ("raw_1x", "raw", 1.0, 420.0),
        ("rescued_420s_1x", "rescued", 1.0, 420.0),
        ("rescued_0s_1x", "rescued", 1.0, 0.0),
        ("rescued_420s_scip_chk_0.5x", "rescued", 0.5, 420.0),
        ("rescued_420s_scip_chk_0.1x", "rescued", 0.1, 420.0),
        ("rescued_0s_scip_chk_0.0x", "rescued", 0.0, 0.0),
    ]

    # Representative practical budget table (SI bytes)
    bench_times_s = [300, 600, 1800, 3600, 7200]
    bench_sizes_mb = [10, 50, 100, 500, 1000, 5000]

    scenario_results = {}
    total_mismatches = 0

    for name, sc, scale, rsec in scenarios:
        recs = build_records(raw, scenario=sc, scip_chk_scale=scale, rescue_chk_sec=rsec)
        ts_ext, ss_ext, va, sa, ta, cells_a = grid_eval_impl_a(recs)
        vb, sb, tb, cells_b = grid_eval_impl_b(recs, ts_ext, ss_ext)
        mm = sum(1 for ca, cb in zip(cells_a, cells_b) if ca != cb)
        total_mismatches += mm
        n_cells = len(cells_a)
        log_frac = log_area_fractions(ts_ext, ss_ext, cells_a, t_max=3600_000, s_max=10_000_000_000)

        # Evaluate representative practical grid
        grid_table = []
        for ts_s in bench_times_s:
            row = {"time_s": ts_s}
            for sm in bench_sizes_mb:
                t_ms = ts_s * 1000
                s_b = sm * 1_000_000
                vc = sum(1 for tm, sz, _ in recs["vorc"] if tm <= t_ms and sz <= s_b)
                sc_c = sum(1 for tm, sz, _ in recs["scip"] if tm <= t_ms and sz <= s_b)
                row[f"{sm}MB"] = f"{vc}:{sc_c}"
            vc_u = sum(1 for tm, sz, _ in recs["vorc"] if tm <= ts_s * 1000)
            sc_u = sum(1 for tm, sz, _ in recs["scip"] if tm <= ts_s * 1000)
            row["unlimited"] = f"{vc_u}:{sc_u}"
            grid_table.append(row)

        # Largest size threshold (at T=3600s) where Vorc still strictly beats SCIP
        vorc_dom_sizes_3600 = [s for s in ss_ext if sum(1 for tm, sz, _ in recs["vorc"] if tm <= 3600_000 and sz <= s) > sum(1 for tm, sz, _ in recs["scip"] if tm <= 3600_000 and sz <= s)]
        max_vorc_dom_mb_3600 = max(vorc_dom_sizes_3600) / 1e6 if vorc_dom_sizes_3600 else 0.0
        vorc_wins_all_tested_10mb_to_max_3600 = all(sum(1 for tm, sz, _ in recs["vorc"] if tm <= 3600_000 and sz <= s) > sum(1 for tm, sz, _ in recs["scip"] if tm <= 3600_000 and sz <= s) for s in ss_ext if 10_000_000 <= s <= max(vorc_dom_sizes_3600)) if vorc_dom_sizes_3600 else False

        # At T=unlimited, max size where Vorc strictly beats SCIP
        vorc_dom_sizes_unlim = [s for s in ss_ext if sum(1 for tm, sz, _ in recs["vorc"] if sz <= s) > sum(1 for tm, sz, _ in recs["scip"] if sz <= s)]
        max_vorc_dom_mb_unlim = max(vorc_dom_sizes_unlim) / 1e6 if vorc_dom_sizes_unlim else 0.0
        vorc_wins_all_tested_10mb_to_max_unlim = all(sum(1 for tm, sz, _ in recs["vorc"] if sz <= s) > sum(1 for tm, sz, _ in recs["scip"] if sz <= s) for s in ss_ext if 10_000_000 <= s <= max(vorc_dom_sizes_unlim)) if vorc_dom_sizes_unlim else False

        scenario_results[name] = {
            "n_vorc_pass": len(recs["vorc"]),
            "n_scip_pass": len(recs["scip"]),
            "n_time_bounds": len(ts_ext),
            "n_size_bounds": len(ss_ext),
            "n_cells": n_cells,
            "impl_a_b_mismatches": mm,
            "grid_cells_win": {"vorc": va, "scip": sa, "tie": ta},
            "grid_cells_pct": {
                "vorc": 100.0 * va / n_cells,
                "scip": 100.0 * sa / n_cells,
                "tie": 100.0 * ta / n_cells,
            },
            "log_area_frac_3600s_10GB": log_frac,
            "max_size_mb_vorc_beats_scip_at_3600s": max_vorc_dom_mb_3600,
            "vorc_wins_all_tested_10mb_to_max_3600": vorc_wins_all_tested_10mb_to_max_3600,
            "max_size_mb_vorc_beats_scip_at_unlim_t": max_vorc_dom_mb_unlim,
            "vorc_wins_all_tested_10mb_to_max_unlim": vorc_wins_all_tested_10mb_to_max_unlim,
            "bench_table_vorc_vs_scip": grid_table,
        }

    out = {
        "reconcile": reconcile,
        "total_impl_a_b_mismatches": total_mismatches,
        "scenarios": scenario_results,
    }
    with open(OUT_DIR / "summary.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
