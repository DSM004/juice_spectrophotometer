#!/usr/bin/env python3
"""
separability.py  -  can THIS run tell its juices apart?

    python3 separability.py RUN.csv
    python3 separability.py RUN.csv --group apple_ --group pine_ --group o_
    python3 separability.py RUN.csv --compare OLDER.csv

Self-contained: it uses only the run in front of it. No training table,
no frozen model, nothing from any other day. That is the point - it
answers "did the instrument resolve these juices today", which is a
different question from "what does the classifier think they are".

THE MATHS
---------
Band ratio, the classification feature. Dividing two absorbances cancels
path length and concentration, because both appear linearly in
Beer-Lambert:

    R = A(l1)/A(l2) = (e1 c L)/(e2 c L) = e1/e2

so R is a property of the dye mixture alone. Crude dilutions do not
invalidate a comparison of R.

Propagated ratio uncertainty, for independent errors:

    sigma_R/R = sqrt[ (s1/A1)^2 + (s2/A2)^2 ]

In practice the channel errors are positively correlated (one blank, one
lamp, one insertion), so the measured SD of R is smaller than this. The
MEASURED SD is used below; the propagated value is printed beside it as
a conservative bound.

Separation between two juices, in standard deviations:

    n_sigma = |R_a - R_b| / sqrt(sigma_a^2 + sigma_b^2)

n_sigma >= 3 is the usual threshold for "resolved". Anything in single
figures is worth reporting honestly rather than rounding up.

It also runs a leave-one-out nearest-centroid check in the two-ratio
space, which tests the decision rule rather than the separation.
"""
import argparse, os, sys, math, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import absorbances

# the three ratios, as (numerator channel, denominator channel, label)
RATIOS = [("FZ", "FXL", "A(450)/A(600)"),
          ("FZ", "F7",  "A(450)/A(690)"),
          ("F4", "F7",  "A(515)/A(690)")]
CHN = {"FZ": "A450", "F4": "A515", "FXL": "A600", "F7": "A690"}


def collect(path, groups=None, white="white"):
    """-> {juice: [ {channel: A, 'S': ...}, ... ]} using label prefixes"""
    A = absorbances(path)
    if white not in A:
        sys.exit(f"{path}: no '{white}' source with blanks")
    out = {}
    for key, a in A[white]["res"].items():
        base = key.split("#")[0]
        if base in ("blank", "dark", "swap") or base.startswith("blank"):
            continue
        if groups:
            hit = [g for g in groups if base.startswith(g)]
            if not hit:
                continue
            name = hit[0].rstrip("_")
        else:
            # default: split on the first digit or underscore
            name = base.split("_")[0]
            name = "".join(ch for ch in name if not ch.isdigit()) or base
        out.setdefault(name, []).append(a)
    return {k: v for k, v in out.items() if len(v) >= 2}


def report(path, groups, label=""):
    G = collect(path, groups)
    if len(G) < 2:
        sys.exit(f"{path}: found {len(G)} group(s) with 2+ fills - "
                 f"use --group to say which labels belong together")

    print("=" * 72)
    print(f"{label or os.path.basename(path)}")
    print("=" * 72)
    print(f"groups: " + ", ".join(f"{k} (n={len(v)})" for k, v in G.items()))

    print("\nabsorbances, mean +/- SD across fills")
    print(f"  {'juice':<12s}" + "".join(f"{CHN[c]:>18s}" for c in ("FZ", "F4", "FXL", "F7")))
    for j, fills in G.items():
        row = f"  {j:<12s}"
        for c in ("FZ", "F4", "FXL", "F7"):
            v = [f[c] for f in fills]
            row += f"{np.mean(v):10.4f}+-{np.std(v, ddof=1):6.4f}"
        print(row)

    worst_overall = {}
    for num, den, name in RATIOS:
        print(f"\n{name}")
        st = {}
        for j, fills in G.items():
            r = [f[num] / f[den] for f in fills]
            m, s = float(np.mean(r)), float(np.std(r, ddof=1))
            # propagated bound, for comparison with the measured SD
            an = [f[num] for f in fills]; ad = [f[den] for f in fills]
            prop = m * math.sqrt((np.std(an, ddof=1) / np.mean(an)) ** 2 +
                                 (np.std(ad, ddof=1) / np.mean(ad)) ** 2)
            st[j] = (m, s)
            print(f"  {j:<12s} R = {m:8.4f} +- {s:.4f}   "
                  f"(propagated bound {prop:.4f})")
        worst = None
        for a, b in itertools.combinations(st, 2):
            m1, s1 = st[a]; m2, s2 = st[b]
            den_ = math.sqrt(s1 ** 2 + s2 ** 2)
            n = abs(m1 - m2) / den_ if den_ > 0 else float("inf")
            flag = "RESOLVED" if n >= 3 else "** NOT RESOLVED **"
            print(f"    {a:>10s} vs {b:<10s} n_sigma = {n:9.2f}   {flag}")
            if worst is None or n < worst[0]:
                worst = (n, f"{a}/{b}")
        print(f"    worst pair: {worst[1]} at {worst[0]:.2f} sigma")
        worst_overall[name] = worst

    print("\nsummary - worst pair on each ratio")
    best = max(worst_overall.items(), key=lambda kv: kv[1][0])
    for name, (n, pair) in worst_overall.items():
        print(f"  {name:<16s} {n:9.2f} sigma   ({pair})")
    print(f"  -> use {best[0]} as the primary feature "
          f"({best[1][0]:.1f} sigma on its worst pair)")

    # leave-one-out nearest centroid in the two best ratios
    feats, ys = [], []
    for j, fills in G.items():
        for f in fills:
            feats.append([f["FZ"] / f["F7"], f["F4"] / f["F7"]])
            ys.append(j)
    feats = np.array(feats)
    ok = 0
    for i in range(len(feats)):
        tr = [(ys[k], feats[k]) for k in range(len(feats)) if k != i]
        cent = {j: np.mean([v for y, v in tr if y == j], 0) for j in G}
        pred = min(cent, key=lambda j: np.linalg.norm(feats[i] - cent[j]))
        ok += pred == ys[i]
    print(f"\nleave-one-out nearest centroid on "
          f"[A(450)/A(690), A(515)/A(690)]: {ok}/{len(feats)} correct "
          f"({100*ok/len(feats):.0f} %)")
    return worst_overall


ap = argparse.ArgumentParser()
ap.add_argument("csvfile")
ap.add_argument("--group", action="append", default=[],
                help="label prefix that defines one juice, e.g. --group p_ "
                     "(repeat). Default: strip digits off the first word.")
ap.add_argument("--compare", default="",
                help="a second run to compare separability against")
a = ap.parse_args()

w1 = report(a.csvfile, a.group, "THIS RUN")
if a.compare:
    w2 = report(a.compare, a.group, "COMPARISON")
    print("\n" + "=" * 72)
    print("SEPARABILITY, this run vs comparison (worst pair on each ratio)")
    print("=" * 72)
    print(f"  {'ratio':<18s}{'this run':>12s}{'comparison':>14s}{'change':>10s}")
    for name in w1:
        if name in w2:
            n1, n2 = w1[name][0], w2[name][0]
            print(f"  {name:<18s}{n1:12.2f}{n2:14.2f}{n1/n2:9.2f}x")
