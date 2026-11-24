"""
blank_stability.py  -  where does the blank variation come from?
-----------------------------------------------------------------
Analyses the A/B/C/D variance-decomposition run: water blank only, white
LED, nothing else changed except one named variable per test.

    A        instrument alone, nothing touched
    B1..Bn   the same cuvette removed and replaced
    R0/R90.. the same cuvette rotated
    LEDIN1.. the LED pulled out and pushed back

For each group it averages within the group (optionally discarding the
first reading, which is still settling) and then reports the spread
BETWEEN groups, which is the handling error the experiment is after.

Usage:
    python analysis/blank_stability.py data/raw/<file>.csv [--channel FXL]
"""

import re
import sys
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FIG_DIR = Path("analysis/figures")
GROUPS = [("A  instrument alone", r"^A$",        "#2E7D52"),
          ("B  repositioning",    r"^B\d+$",     "#C0392B"),
          ("R  rotation",         r"^R\d+",      "#2c6ebb"),
          ("LED  reseating",      r"^LEDIN\d+$", "#7B3F9E")]


def summarise(df, pattern, ch, drop_first):
    """Mean of each matching label, in time order."""
    labs = [l for l in df.label.unique() if re.match(pattern, str(l))]
    labs.sort(key=lambda l: df[df.label == l]["t"].min())
    out = []
    for l in labs:
        sub = df[df.label == l].sort_values("t")
        raw = sub[ch].values
        if drop_first and len(sub) > 1:
            sub = sub.iloc[1:]
        out.append((l, sub[ch].mean(), sub[ch].std(ddof=1) if len(sub) > 1 else 0.0,
                    len(sub), raw))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--channel", default="FXL")
    ap.add_argument("--keep-first", action="store_true",
                    help="keep the first reading of each group (default: discard)")
    args = ap.parse_args()

    ch = args.channel
    df = pd.read_csv(args.csv)
    df["label"] = df["label"].fillna("").astype(str)
    df["t"] = pd.to_datetime(df["pc_time"])
    df = df[df.label != "swap"]
    drop_first = not args.keep_first

    print(f"\nFile    : {Path(args.csv).name}")
    print(f"Channel : {ch}")
    print(f"First reading of each group: {'kept' if args.keep_first else 'DISCARDED'}\n")

    summary = {}
    for title, pat, _ in GROUPS:
        rows = summarise(df, pat, ch, drop_first)
        if not rows:
            continue
        means = np.array([r[1] for r in rows])
        if len(rows) == 1:
            # Only one label (test A): the spread that matters is across the
            # individual readings over time, not between groups.
            v = np.concatenate([r[4] for r in rows])
            spread = 100 * (v.max() - v.min()) / v.mean()
            sd_pct = 100 * v.std(ddof=1) / v.mean()
        else:
            spread = 100 * (means.max() - means.min()) / means.mean()
            sd_pct = 100 * means.std(ddof=1) / means.mean()
        summary[title] = (means, spread, sd_pct)

        print(f"=== {title} ===")
        print(f"  {'label':10s}{'mean':>10s}{'SD':>8s}{'n':>4s}{'vs first':>10s}")
        for l, m, s, n, _ in rows:
            print(f"  {l:10s}{m:10.1f}{s:8.2f}{n:4d}{100*(m-means[0])/means[0]:+9.2f} %")
        print(f"  --> spread (max-min) = {spread:.2f} %   SD across groups = {sd_pct:.2f} %\n")

    # worst within-group jumps: a sign the reading had not settled
    print("=== within-group jumps (first reading vs the rest) ===")
    for title, pat, _ in GROUPS:
        for l, m, s, n, raw in summarise(df, pat, ch, drop_first):
            if len(raw) > 1:
                jump = 100 * (raw[0] - np.mean(raw[1:])) / np.mean(raw[1:])
                if abs(jump) > 3:
                    print(f"  {l:10s} first = {raw[0]:8.1f}, rest = {np.mean(raw[1:]):8.1f}"
                          f"  ({jump:+.1f} %)")
    print()

    # ---------------- verdict ----------------
    if summary:
        print("=== VERDICT ===")
        order = sorted(summary.items(), key=lambda kv: -kv[1][1])
        for title, (_, spread, _) in order:
            print(f"  {title:22s} {spread:7.2f} %")
        worst, (_, wspread, _) = order[0]
        a = summary.get("A  instrument alone", (None, 0, 0))[1]
        print(f"\n  Instrument alone      : {a:.2f} %")
        print(f"  Largest handling term : {worst} at {wspread:.2f} %")
        if a > 0:
            print(f"  Handling is {wspread/a:.0f}x the instrument's own stability.")
        print(f"\n  Target for the freshness series: under 2 %.")
        print(f"  {'MET' if wspread < 2 else 'NOT MET - fix before measuring juice'}")

    # ---------------- plot ----------------
    ink = "#1f2328"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": ink, "axes.labelcolor": ink,
                         "text.color": ink, "xtick.color": ink, "ytick.color": ink,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "white", "axes.facecolor": "white"})
    fig, ax = plt.subplots(1, 3, figsize=(13.2, 4.0))

    # (a) test A time series
    a_rows = df[df.label == "A"].sort_values("t")
    if len(a_rows):
        mins = (a_rows["t"] - a_rows["t"].min()).dt.total_seconds() / 60
        v = a_rows[ch].values
        ax[0].plot(mins, v, "-", color="#2E7D52", lw=1.4)
        ax[0].axhline(v.mean(), color=ink, lw=0.9, ls=(0, (4, 3)))
        band = 0.02 * v.mean()
        ax[0].fill_between([mins.min(), mins.max()], v.mean()-band, v.mean()+band,
                           color="#2E7D52", alpha=0.10)
        ax[0].text(0.03, 0.06, f"spread {100*(v.max()-v.min())/v.mean():.2f} %\n"
                               f"shaded band = ±2 %",
                   transform=ax[0].transAxes, fontsize=8, color="#2E7D52")
    ax[0].set_xlabel("Minutes"); ax[0].set_ylabel(f"{ch} counts")
    ax[0].set_title("(a) Test A — nothing touched", loc="left",
                    fontweight="bold", fontsize=10)

    # (b) each handling test as points
    xoff, ticks, tlabels = 0, [], []
    for title, pat, col in GROUPS[1:]:
        rows = summarise(df, pat, ch, drop_first)
        if not rows:
            continue
        xs = np.arange(len(rows)) + xoff
        ys = [r[1] for r in rows]
        ax[1].plot(xs, ys, "o", color=col, mec="white", ms=8, label=title.split("  ")[1])
        ticks.append(np.mean(xs)); tlabels.append(title.split("  ")[1])
        xoff += len(rows) + 1
    if len(a_rows):
        ax[1].axhline(a_rows[ch].mean(), color="#2E7D52", lw=1.4, ls=(0, (4, 3)))
        ax[1].text(0.02, 0.93, "dashed = test A mean", transform=ax[1].transAxes,
                   fontsize=8, color="#2E7D52")
    ax[1].set_xticks(ticks); ax[1].set_xticklabels(tlabels, fontsize=8.5)
    ax[1].set_ylabel(f"{ch} counts")
    ax[1].set_title("(b) Every time something is touched", loc="left",
                    fontweight="bold", fontsize=10)

    # (c) spread bar chart
    names = [t.split("  ")[0] + " " + t.split("  ")[1] for t in summary]
    spreads = [summary[t][1] for t in summary]
    cols = [c for t, _, c in GROUPS if t in summary]
    ax[2].barh(range(len(names)), spreads, color=cols, alpha=0.85)
    for i, s in enumerate(spreads):
        ax[2].text(s + max(spreads)*0.02, i, f"{s:.1f} %", va="center",
                   fontsize=9, fontweight="bold")
    ax[2].axvline(2.0, color=ink, lw=1.2, ls=(0, (4, 3)))
    ax[2].text(2.3, -0.42, "target 2 %", fontsize=8, color=ink)
    ax[2].set_yticks(range(len(names))); ax[2].set_yticklabels(names, fontsize=8.5)
    ax[2].set_xlabel("Spread, max − min (%)")
    ax[2].set_title("(c) Where the variation lives", loc="left",
                    fontweight="bold", fontsize=10)
    ax[2].invert_yaxis()

    fig.tight_layout()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out = FIG_DIR / f"{Path(args.csv).stem}_stability.png"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
