"""
analyse_stability.py  -  blank stability, 2026-11-24 18:03
-----------------------------------------------------------
Three tests in one run:
  A   cuvette untouched, lid on, LED on          -> instrument alone
  C   cuvette ROTATED  90 -> 180 -> 270 -> 0 -> 90 -> orientation effect
  B   cuvette LIFTED and REPLACED x3             -> handling penalty

Reports, per channel: mean, SD, relative SD, and the equivalent absorbance
error dA = log10(1 + s/xbar).

Usage:  python analysis/analyse_stability.py data/raw/<file>.csv
Licence: MIT
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

CH = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
WL = np.array([405,425,450,475,515,550,555,600,640,690,745,855], float)
KEY = "FXL"                 # headline channel, 600 nm
INK = "#1f2328"


def dA(rel):
    """Relative intensity error -> absorbance error, since A = -log10(I/I0)."""
    return np.log10(1.0 + rel)


def blocks(df, label, gap=30.0):
    """Time-contiguous runs of one label. '90' appears twice, so split them."""
    sub = df[df.label == label].sort_values("sec")
    if sub.empty:
        return []
    out, cur = [], [sub.index[0]]
    for p, i in zip(sub.index[:-1], sub.index[1:]):
        if sub.loc[i, "sec"] - sub.loc[p, "sec"] > gap:
            out.append(cur); cur = []
        cur.append(i)
    out.append(cur)
    return out


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "stab.csv")
    df = pd.read_csv(path)
    df["label"] = df["label"].fillna("").astype(str).str.strip()
    df["t"] = pd.to_datetime(df.pc_time)
    df["sec"] = (df.t - df.t.iloc[0]).dt.total_seconds()
    k = CH.index(KEY)

    print(f"\nFile {path.name}   {len(df)} rows   gain {df.gain.iloc[0]:.0f}  "
          f"ATIME {df.atime.iloc[0]}  ASTEP {df.astep.iloc[0]}")

    # ================= TEST A =================
    A = df[df.label == "A"][CH].astype(float)
    tA = df[df.label == "A"]["sec"]
    mA, sA = A.mean().values, A.std(ddof=1).values
    relA = sA / mA
    print("\n" + "=" * 76)
    print(f"TEST A   cuvette untouched, n = {len(A)}, "
          f"{(tA.max()-tA.min())/60:.1f} min")
    print("=" * 76)
    print(f"{'':10s}" + "".join(f"{c:>8s}" for c in CH))
    print(f"{'mean':10s}" + "".join(f"{x:8.0f}" for x in mA))
    print(f"{'SD':10s}" + "".join(f"{x:8.1f}" for x in sA))
    print(f"{'SD %':10s}" + "".join(f"{100*x:8.3f}" for x in relA))
    print(f"{'dA':10s}" + "".join(f"{dA(x):8.5f}" for x in relA))

    # the step inside A
    y = A[KEY].values
    jump = np.argmax(np.abs(np.diff(y)))
    print(f"\n  largest single step: {y[jump]:.0f} -> {y[jump+1]:.0f} "
          f"({100*(y[jump+1]/y[jump]-1):+.2f} %) at "
          f"t = {tA.values[jump+1]/60:.1f} min")
    pre, post = y[:jump+1], y[jump+1:]
    print(f"  before the step: mean {pre.mean():.0f}  SD {pre.std(ddof=1):.1f}  "
          f"({100*pre.std(ddof=1)/pre.mean():.3f} %)  n={len(pre)}")
    print(f"  after  the step: mean {post.mean():.0f}  SD {post.std(ddof=1):.1f}  "
          f"({100*post.std(ddof=1)/post.mean():.3f} %)  n={len(post)}")

    # ================= TEST C =================
    rot_order = ["90", "180", "270", "0", "90"]
    seen90 = 0
    rows = []
    for lab in ["90", "180", "270", "0"]:
        for bi, b in enumerate(blocks(df, lab)):
            v = df.loc[b, CH].astype(float)
            rows.append((lab, bi, df.loc[b, "sec"].mean(),
                         v.mean().values, v.std(ddof=1).values, len(b)))
    rows.sort(key=lambda r: r[2])

    print("\n" + "=" * 76)
    print("TEST C   cuvette ROTATED in the well (order as measured)")
    print("=" * 76)
    print(f"{'orient':10s}{'t/min':>7s}{'n':>4s}" + "".join(f"{c:>8s}" for c in CH[:8]))
    Cm = []
    for lab, bi, t, m, s, n in rows:
        tag = f"{lab} deg" + (" (2nd)" if bi else "")
        print(f"{tag:10s}{t/60:7.1f}{n:4d}" + "".join(f"{x:8.0f}" for x in m[:8]))
        Cm.append(m)
    Cm = np.array(Cm)

    # between-orientation spread, using the FIRST visit to each orientation
    first = np.array([r[3] for r in rows if r[1] == 0])
    sC = first.std(axis=0, ddof=1); relC = sC / first.mean(axis=0)
    print(f"\n{'SD (4 orient)':14s}" + "".join(f"{x:8.1f}" for x in sC[:8]))
    print(f"{'SD %':14s}" + "".join(f"{100*x:8.3f}" for x in relC[:8]))
    print(f"{'dA':14s}" + "".join(f"{dA(x):8.5f}" for x in relC[:8]))

    # the 90-degree repeat: an internal control
    n90 = [r for r in rows if r[0] == "90"]
    if len(n90) == 2:
        a, b2 = n90[0][3], n90[1][3]
        d90 = (b2 - a) / a
        print(f"\n  90 deg measured twice, {(n90[1][2]-n90[0][2])/60:.1f} min apart:")
        print(f"{'  diff %':14s}" + "".join(f"{100*x:8.3f}" for x in d90[:8]))
        print(f"  mean |diff| over all channels = {100*np.abs(d90).mean():.3f} %")

    # ================= TEST B =================
    pos = []
    for lab in ("Position1", "Position2", "Position3"):
        v = df[df.label == lab][CH].astype(float)
        if len(v):
            pos.append((lab, v.mean().values, v.std(ddof=1).values, len(v)))
    print("\n" + "=" * 76)
    print("TEST B   cuvette LIFTED OUT and REPLACED")
    print("=" * 76)
    print(f"{'position':12s}{'n':>4s}" + "".join(f"{c:>8s}" for c in CH[:8]))
    for lab, m, s, n in pos:
        print(f"{lab:12s}{n:4d}" + "".join(f"{x:8.0f}" for x in m[:8]))
    Pm = np.array([p[1] for p in pos])
    sB = Pm.std(axis=0, ddof=1); relB = sB / Pm.mean(axis=0)
    print(f"\n{'SD (3 pos)':14s}" + "".join(f"{x:8.1f}" for x in sB[:8]))
    print(f"{'SD %':14s}" + "".join(f"{100*x:8.3f}" for x in relB[:8]))
    print(f"{'dA':14s}" + "".join(f"{dA(x):8.5f}" for x in relB[:8]))
    within_B = np.array([p[2] for p in pos]).mean(axis=0)
    print(f"{'within-pos SD':14s}" + "".join(f"{x:8.1f}" for x in within_B[:8]))

    # ================= SUMMARY =================
    print("\n" + "=" * 76)
    print(f"ERROR BUDGET at {KEY} ({WL[k]:.0f} nm)")
    print("=" * 76)
    terms = [("A  untouched",        relA[k]),
             ("A  after the step",   post.std(ddof=1)/post.mean()),
             ("C  rotation",         relC[k]),
             ("B  repositioning",    relB[k])]
    print(f"  {'term':22s}{'SD %':>9s}{'dA (AU)':>11s}{'x worse than A':>16s}")
    for name, r in terms:
        print(f"  {name:22s}{100*r:9.3f}{dA(r):11.5f}"
              f"{r/relA[k]:16.1f}")
    print(f"\n  yesterday, reseating at a marked orientation: 22.6 %")
    print(f"  yesterday, blank spread across a 7 min run:    3.27 %")

    plots(df, A, tA, rows, pos, relA, relC, relB, mA, path, k,
          pre.std(ddof=1) / pre.mean())


def plots(df, A, tA, rows, pos, relA, relC, relB, mA, path, k, rel_pre):
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK,
                         "axes.labelcolor": INK, "text.color": INK,
                         "xtick.color": INK, "ytick.color": INK,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "white"})
    out = Path("analysis/figures"); out.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(1, 3, figsize=(15.0, 4.1))

    # (a) Test A time series
    a = ax[0]
    y = A[KEY].values; t = (tA.values - tA.values[0]) / 60
    a.plot(t, 100 * (y / y[0] - 1), "o-", ms=4, lw=1.2, color="#2C6EBB", mec="white")
    a.axhline(0, color=INK, lw=0.8, ls="--")
    a.set_xlabel("minutes"); a.set_ylabel("FXL counts, % change")
    a.set_title("(a) Test A — cuvette untouched", loc="left",
                fontweight="bold", fontsize=10)

    # (b) rotation and repositioning
    b = ax[1]
    labs, vals = [], []
    for lab, bi, tt, m, s, n in rows:
        labs.append(f"{lab}°" + ("\n(2nd)" if bi else "")); vals.append(m[k])
    for lab, m, s, n in pos:
        labs.append(lab.replace("Position", "Pos ")); vals.append(m[k])
    cols = ["#7B3F9E"] * len(rows) + ["#C8780A"] * len(pos)
    ref = np.mean([m[k] for _, _, _, m, _, _ in rows])
    b.bar(range(len(vals)), [100 * (v / ref - 1) for v in vals], color=cols,
          alpha=0.9)
    b.axhline(0, color=INK, lw=0.8)
    b.set_xticks(range(len(labs))); b.set_xticklabels(labs, fontsize=7)
    b.set_ylabel("FXL, % from the rotation mean")
    b.set_title("(b) Rotation (purple) vs repositioning (amber)",
                loc="left", fontweight="bold", fontsize=10)

    # (c) error budget
    c = ax[2]
    names = ["A untouched\n(before step)", "A\nwhole block", "C\nrotation",
             "B\nreposition", "yesterday\nreseat"]
    v = [100 * rel_pre, 100 * relA[k], 100 * relC[k], 100 * relB[k], 22.6]
    c.bar(names, v, color=["#2E7D52", "#8FBF7A", "#7B3F9E", "#C8780A", "#C0392B"],
          alpha=0.9)
    c.set_yscale("log"); c.set_ylabel("relative SD at 600 nm (%)")
    c.tick_params(axis="x", labelsize=7.5)
    for i, x in enumerate(v):
        c.text(i, x * 1.2, f"{x:.3f}%" if x < 0.1 else f"{x:.2f}%",
               ha="center", fontsize=7.5)
    c.set_title("(c) Error budget", loc="left", fontweight="bold", fontsize=10)

    fig.tight_layout()
    fig.savefig(out / f"{path.stem}_stability.png", dpi=200, bbox_inches="tight")
    print(f"\nSaved {out}/{path.stem}_stability.png")


if __name__ == "__main__":
    main()
