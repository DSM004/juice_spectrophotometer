"""
analyse_2033.py  -  juice run of 2026-11-23 20:23, after the LED drive change
-----------------------------------------------------------------------------
Apple neat; pineapple and orange diluted to 25 % v/v in water.
White LED, gain 256x, ATIME 99, ASTEP 599  ->  full scale 60 000 counts.

What it does
------------
1. Dark correction and a time-INTERPOLATED blank for every fill, so blank
   drift during the run does not leak into the absorbances.
2. Absorbance, within-fill SD and between-fill SD per channel.
3. Neat-equivalent absorbance (divide by the dilution factor).
4. NIR (855 nm) scattering correction.
5. Four figures.

Usage
-----
    python analysis/analyse_2033.py data/raw/<file>.csv

Licence: MIT
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# --------------------------------------------------------------------
# Channel table: AS7343 peak wavelengths from the datasheet.
# VIS is the unfiltered clear channel - an intensity check, not a
# spectral point, so it never goes on a wavelength axis.
# --------------------------------------------------------------------
CHANNELS = [("F1", 405), ("F2", 425), ("FZ", 450), ("F3", 475),
            ("F4", 515), ("F5", 550), ("FY", 555), ("FXL", 600),
            ("F6", 640), ("F7", 690), ("F8", 745), ("NIR", 855)]
CH = [c for c, _ in CHANNELS]
WL = np.array([w for _, w in CHANNELS], float)

FULL_SCALE = 60_000          # (ATIME+1)*(ASTEP+1), capped at 65 535
MIN_BLANK  = 500             # a channel needs this many blank counts
STRAY_FRAC = 0.005           # assumed stray-light floor, 0.5 % of blank
SCATTER_REF = "NIR"

# dilution factor actually in the cuvette
DILUTION = {"apple": 1.00, "pine": 0.25, "orange": 0.25}

COLOURS = {"apple": "#5B9E3F", "pine": "#D4860B", "orange": "#D4442B"}
NICE    = {"apple": "apple (neat)", "pine": "pineapple (25 %)",
           "orange": "orange (25 %)"}
FIGDIR  = Path("analysis/figures")
INK     = "#1f2328"

# Blank counts recorded at 20:06 on the same evening, BEFORE the LED
# drive was changed, with nothing in the cuvette well. Kept here only as
# a reference line on figure 5.
BEFORE = np.array([34.9, 106.0, 647.4, 803.5, 1210.1, 775.0,
                   3149.5, 3768.1, 3199.8, 1766.5, 283.1, 184.0])


# ====================================================================
# loading and grouping
# ====================================================================
def load(path):
    df = pd.read_csv(path)
    df["label"] = df["label"].fillna("").astype(str).str.strip()
    df["t"] = pd.to_datetime(df["pc_time"])
    df["sec"] = (df["t"] - df["t"].iloc[0]).dt.total_seconds()
    return df


def cluster(df, mask, gap=30.0):
    """
    Split the rows selected by `mask` into groups that are contiguous in
    time AND share a label.

    A blank measured at 20:24 and another at 20:31 are two separate
    estimates of the lamp, not six replicates of one. Averaging them
    together would hide any drift between them, which is exactly the
    thing we need to see, so rows more than `gap` seconds apart start a
    new group. A change of label also starts a new group, so that
    'blank' and 'blank with water' are never merged - they are different
    states of the cuvette, not repeats of the same one.
    """
    sub = df[mask].sort_values("sec")
    if sub.empty:
        return []
    groups, cur = [], [sub.index[0]]
    for prev, idx in zip(sub.index[:-1], sub.index[1:]):
        split = (sub.loc[idx, "sec"] - sub.loc[prev, "sec"] > gap
                 or sub.loc[idx, "label"] != sub.loc[prev, "label"])
        if split:
            groups.append(cur); cur = []
        cur.append(idx)
    groups.append(cur)
    return groups


def juice_of(label):
    low = label.lower()
    for key in ("apple", "pine", "orange"):
        if low.startswith(key):
            return key
    return None


# ====================================================================
# the physics
# ====================================================================
def interp_blank(blank_t, blank_v, t):
    """
    Blank counts at time t, linearly interpolated between the bracketing
    blank groups.

        I_blank(t) = I_1 + (I_2 - I_1) * (t - t_1) / (t_2 - t_1)

    The lamp drifts slowly through the run, so a fill measured midway
    between two blanks should be referenced to the midpoint, not to
    whichever blank happens to be nearest.
    """
    return np.array([np.interp(t, blank_t, blank_v[:, j])
                     for j in range(blank_v.shape[1])])


def absorbance(I_sample, I_blank, I_dark):
    """
    Beer-Lambert absorbance from raw counts.

        A = -log10( (I_sample - I_dark) / (I_blank - I_dark) )

    Clipped at a small positive number so a channel that has fallen to
    the floor returns a large finite value rather than +inf.
    """
    num = np.clip(I_sample - I_dark, 1e-9, None)
    den = np.clip(I_blank  - I_dark, 1e-9, None)
    return -np.log10(num / den)


# ====================================================================
def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = Path(sys.argv[1])
    df = load(path)

    # ---------------- dark ----------------
    dark = df[df.label == "dark"][CH].astype(float).mean().values
    print(f"\nFile        : {path.name}")
    print(f"Rows        : {len(df)}")
    print(f"Dark        : max {dark.max():.1f} counts "
          f"({CH[int(np.argmax(dark))]}) - negligible\n")

    # ---------------- blanks ----------------
    is_blank = df.label.str.lower().str.startswith("blank")
    bgroups = cluster(df, is_blank)
    blank_t = np.array([df.loc[g, "sec"].mean() for g in bgroups])
    blank_v = np.array([df.loc[g, CH].astype(float).mean().values
                        for g in bgroups])

    print(f"{len(bgroups)} blank groups:")
    print(f"{'t (s)':>7s} {'n':>3s} {'label':<17s}"
          + "".join(f"{c:>8s}" for c in CH))
    for t, g, v in zip(blank_t, bgroups, blank_v):
        print(f"{t:7.0f} {len(g):3d} {df.loc[g[0], 'label']:<17s}"
              + "".join(f"{x:8.0f}" for x in v))

    ref = blank_v.mean(axis=0)
    drift = 100 * blank_v.std(axis=0, ddof=1) / ref
    print(f"\n{'drift %':>11s} " + "".join(f"{d:8.2f}" for d in drift))
    print(f"{'mean':>11s} " + "".join(f"{x:8.0f}" for x in ref))
    print(f"{'% of FS':>11s} " + "".join(f"{100*x/FULL_SCALE:8.1f}" for x in ref))
    usable = [c for c, x in zip(CH, ref) if x >= MIN_BLANK]
    print(f"\nUsable channels ({MIN_BLANK}+ blank counts): "
          f"{len(usable)}/{len(CH)}  {usable}\n")

    # ---------------- fills ----------------
    fills = {}
    for lab in df.label.unique():
        j = juice_of(lab)
        if j is None:
            continue
        rows = df[df.label == lab]
        I = rows[CH].astype(float).values
        t = rows["sec"].mean()
        Ib = interp_blank(blank_t, blank_v, t)
        A = np.array([absorbance(r, Ib, dark) for r in I])
        fills[lab] = dict(juice=j, t=t, n=len(I),
                          counts=I.mean(axis=0),
                          A=A.mean(axis=0),
                          A_sd=A.std(axis=0, ddof=1) if len(A) > 1
                               else np.zeros(len(CH)),
                          blank=Ib)

    # ---------------- per-juice summary ----------------
    print("=" * 78)
    print("ABSORBANCE PER FILL  (dark-corrected, time-interpolated blank)")
    print("=" * 78)
    hdr = f"{'fill':10s}" + "".join(f"{c:>8s}" for c in CH)
    print(hdr); print("-" * len(hdr))
    for lab in sorted(fills, key=lambda k: fills[k]["t"]):
        f = fills[lab]
        print(f"{lab:10s}" + "".join(f"{a:8.3f}" for a in f["A"]))

    juices = {}
    print("\n" + "=" * 78)
    print("BETWEEN-FILL REPRODUCIBILITY")
    print("=" * 78)
    for j in ("apple", "pine", "orange"):
        labs = [l for l in fills if fills[l]["juice"] == j]
        if not labs:
            continue
        stack = np.array([fills[l]["A"] for l in labs])
        within = np.array([fills[l]["A_sd"] for l in labs]).mean(axis=0)
        juices[j] = dict(A=stack.mean(axis=0),
                         between=stack.std(axis=0, ddof=1),
                         within=within, n=len(labs),
                         counts=np.array([fills[l]["counts"]
                                          for l in labs]).mean(axis=0))
        A = juices[j]["A"]; b = juices[j]["between"]
        pct = 100 * b / np.where(np.abs(A) > 1e-6, np.abs(A), np.nan)
        print(f"\n{NICE[j]}  (n = {len(labs)} fills)")
        print(f"  {'':8s}" + "".join(f"{c:>8s}" for c in CH))
        print(f"  {'A':8s}" + "".join(f"{x:8.3f}" for x in A))
        print(f"  {'SD btwn':8s}" + "".join(f"{x:8.4f}" for x in b))
        print(f"  {'SD %':8s}" + "".join(f"{x:8.1f}" for x in pct))
        print(f"  {'SD within':8s}" + "".join(f"{x:8.4f}" for x in within))

    # ---------------- floor warning ----------------
    print("\n" + "=" * 78)
    print("DYNAMIC-RANGE CHECK   (stray-light floor assumed "
          f"{100*STRAY_FRAC:.1f} % of blank)")
    print("=" * 78)
    A_max = -np.log10(STRAY_FRAC)
    print(f"Ceiling on measurable absorbance: A_max = -log10({STRAY_FRAC}) "
          f"= {A_max:.2f} AU")
    for j, d in juices.items():
        bad = [f"{c}({a:.2f})" for c, a in zip(CH, d["A"]) if a > 0.8 * A_max]
        if bad:
            print(f"  {NICE[j]:20s} within 20 % of the ceiling: "
                  f"{', '.join(bad)}")
        else:
            print(f"  {NICE[j]:20s} all channels comfortably on scale")

    # ---------------- neat-equivalent ----------------
    print("\n" + "=" * 78)
    print("NEAT-EQUIVALENT ABSORBANCE   A_neat = A_measured / dilution")
    print("=" * 78)
    for j, d in juices.items():
        d["A_neat"] = d["A"] / DILUTION[j]
        d["neat_sd"] = d["between"] / DILUTION[j]
        print(f"  {NICE[j]:20s} /{DILUTION[j]:.2f}  ->  "
              + "".join(f"{x:7.2f}" for x in d["A_neat"]))

    # ---------------- scattering correction ----------------
    k = CH.index(SCATTER_REF)
    print("\n" + "=" * 78)
    print(f"SCATTERING CORRECTION   A_corr(lambda) = A(lambda) - A({SCATTER_REF})")
    print("=" * 78)
    for j, d in juices.items():
        d["A_corr"] = d["A_neat"] - d["A_neat"][k]
        print(f"  {NICE[j]:20s} A(855) = {d['A_neat'][k]:6.3f}  ->  "
              + "".join(f"{x:7.2f}" for x in d["A_corr"]))

    # ---------------- separation ----------------
    print("\n" + "=" * 78)
    print("PAIRWISE SEPARATION")
    print("=" * 78)
    names = list(juices)
    for i in range(len(names)):
        for m in range(i + 1, len(names)):
            a, b = juices[names[i]], juices[names[m]]
            shape_a = a["A"] / a["A"].sum()
            shape_b = b["A"] / b["A"].sum()
            rms_shape = float(np.sqrt(np.mean((shape_a - shape_b) ** 2)))
            dmag = float(np.mean(np.abs(a["A_neat"] - b["A_neat"])))
            pooled = float(np.sqrt(np.mean(a["between"] ** 2 +
                                           b["between"] ** 2)))
            print(f"  {names[i]:7s} vs {names[m]:7s}: "
                  f"shape RMS {rms_shape:.4f}   "
                  f"mean |dA_neat| {dmag:6.2f}   "
                  f"pooled noise {pooled:.4f}   "
                  f"SNR {dmag/pooled if pooled else float('inf'):.0f}")

    # ---------------- stray-light bias on the darkest channel ----------
    print("\n" + "=" * 78)
    print("STRAY-LIGHT BIAS   (how wrong is A if a fraction s of the blank")
    print("                    reaches the detector past the sample?)")
    print("=" * 78)
    print("   T_meas = T_true + s     ->     A_true = -log10(T_meas - s)")
    for j, d in juices.items():
        Tm = 10 ** (-d["A"][0])                      # F1 = 405 nm
        print(f"\n  {NICE[j]:20s} F1: T_meas = {Tm:.5f}  "
              f"(A_meas = {d['A'][0]:.3f})")
        for s in (0.000, 0.002, 0.005, 0.010):
            if Tm - s <= 0:
                print(f"      s = {s:.3f}  ->  unmeasurable "
                      f"(stray light alone exceeds the signal)")
            else:
                At = -np.log10(Tm - s)
                print(f"      s = {s:.3f}  ->  A_true = {At:6.3f}   "
                      f"error {At - d['A'][0]:+.3f} AU")

    # ---------------- dilution-invariant band ratios -------------------
    print("\n" + "=" * 78)
    print("BAND RATIOS   R = A(lambda_1) / A(lambda_2)")
    print("A ratio cancels concentration and path length, so it compares")
    print("juices measured at different dilutions on equal terms.")
    print("Relative error:  sigma_R/R = sqrt( (s1/A1)^2 + (s2/A2)^2 )")
    print("=" * 78)
    RATIOS = [("F1", "FXL"), ("FZ", "FXL"), ("F1", "NIR"), ("FZ", "F7")]
    table = {}
    for n1, n2 in RATIOS:
        i, k2 = CH.index(n1), CH.index(n2)
        print(f"\n  R = A({n1} {WL[i]:.0f} nm) / A({n2} {WL[k2]:.0f} nm)")
        vals = {}
        for j, d in juices.items():
            a1, a2 = d["A"][i], d["A"][k2]
            s1, s2 = d["between"][i], d["between"][k2]
            R = a1 / a2
            sR = R * np.sqrt((s1 / a1) ** 2 + (s2 / a2) ** 2)
            vals[j] = (R, sR)
            print(f"      {NICE[j]:20s} R = {R:6.3f} +/- {sR:.3f}")
        table[(n1, n2)] = vals
        names = list(vals)
        for p in range(len(names)):
            for q in range(p + 1, len(names)):
                R1, s1 = vals[names[p]]; R2, s2 = vals[names[q]]
                sep = abs(R1 - R2) / np.sqrt(s1 ** 2 + s2 ** 2)
                print(f"        {names[p]:7s} vs {names[q]:7s}: "
                      f"gap {abs(R1-R2):.3f}  =  {sep:5.1f} sigma")

    plots(df, blank_t, blank_v, ref, juices, fills, path, table)


# ====================================================================
def plots(df, blank_t, blank_v, ref, juices, fills, path, table):
    plt.rcParams.update({
        "font.size": 9, "axes.edgecolor": INK, "axes.labelcolor": INK,
        "text.color": INK, "xtick.color": INK, "ytick.color": INK,
        "axes.spines.top": False, "axes.spines.right": False,
        "figure.facecolor": "white", "axes.facecolor": "white"})
    FIGDIR.mkdir(parents=True, exist_ok=True)
    stem = path.stem

    # ---- fig 1 : blank stability + headroom ----
    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.0))
    a = ax[0]
    for j, c in enumerate(CH):
        a.plot(blank_t / 60, 100 * blank_v[:, j] / blank_v[:, j].mean(),
               "o-", ms=4, lw=1.2, alpha=0.75, label=c)
    a.axhline(100, color=INK, lw=0.8, ls="--")
    a.set_xlabel("time into the run (min)")
    a.set_ylabel("blank counts (% of that channel's mean)")
    a.set_title("(a) Blank drift through the run", loc="left",
                fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=6.5, ncol=4)

    b = ax[1]
    y = np.arange(len(CH))
    b.barh(y, 100 * ref / FULL_SCALE, color="#2C6EBB", alpha=0.85)
    b.set_yticks(y); b.set_yticklabels(CH, fontsize=7.5)
    b.invert_yaxis()
    b.axvline(100 * MIN_BLANK / FULL_SCALE, color="#C0392B", lw=1.4, ls="--")
    b.text(100 * MIN_BLANK / FULL_SCALE + 1, len(CH) - 0.4,
           f"{MIN_BLANK}-count\nusability floor", color="#C0392B", fontsize=7)
    b.set_xlabel(f"blank counts as % of full scale ({FULL_SCALE:,})")
    b.set_title("(b) Light level now available", loc="left",
                fontweight="bold", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIGDIR / f"{stem}_fig1_blank.png", dpi=200, bbox_inches="tight")

    # ---- fig 2 : absorbance as measured + normalised shape ----
    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.2))
    a = ax[0]
    for j, d in juices.items():
        a.errorbar(WL, d["A"], yerr=d["between"], fmt="o-", color=COLOURS[j],
                   ms=5, lw=1.8, capsize=3, mec="white", label=NICE[j])
    a.set_xlabel("channel peak wavelength (nm)")
    a.set_ylabel("absorbance (AU)")
    a.set_title("(a) As measured in the cuvette", loc="left",
                fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=8)

    b = ax[1]
    for j, d in juices.items():
        b.plot(WL, d["A"] / d["A"].sum(), "o-", color=COLOURS[j],
               ms=5, lw=1.8, mec="white", label=NICE[j])
    b.set_xlabel("channel peak wavelength (nm)")
    b.set_ylabel("fraction of total absorbance")
    b.set_title("(b) Normalised shape — magnitude removed", loc="left",
                fontweight="bold", fontsize=10)
    b.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGDIR / f"{stem}_fig2_spectra.png", dpi=200, bbox_inches="tight")

    # ---- fig 3 : neat-equivalent and scatter-corrected ----
    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.2))
    a = ax[0]
    for j, d in juices.items():
        a.errorbar(WL, d["A_neat"], yerr=d["neat_sd"], fmt="o-",
                   color=COLOURS[j], ms=5, lw=1.8, capsize=3, mec="white",
                   label=f"{NICE[j]}  x{1/DILUTION[j]:.0f}")
    a.set_xlabel("channel peak wavelength (nm)")
    a.set_ylabel("neat-equivalent absorbance (AU)")
    a.set_title("(a) Scaled to neat juice", loc="left",
                fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=8)

    b = ax[1]
    for j, d in juices.items():
        b.plot(WL, d["A_corr"], "o-", color=COLOURS[j], ms=5, lw=1.8,
               mec="white", label=NICE[j])
    b.axhline(0, color=INK, lw=0.8, ls="--")
    b.set_xlabel("channel peak wavelength (nm)")
    b.set_ylabel(f"A(lambda) - A({SCATTER_REF})  (AU)")
    b.set_title(f"(b) After subtracting A({SCATTER_REF})", loc="left",
                fontweight="bold", fontsize=10)
    b.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGDIR / f"{stem}_fig3_corrected.png", dpi=200,
                bbox_inches="tight")

    # ---- fig 4 : fill-to-fill repeatability ----
    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.0))
    a = ax[0]
    order = sorted(fills, key=lambda k: fills[k]["t"])
    for j in juices:
        labs = [l for l in order if fills[l]["juice"] == j]
        xs = [fills[l]["t"] / 60 for l in labs]
        ys = [fills[l]["A"][CH.index("FXL")] for l in labs]
        a.plot(xs, ys, "o-", color=COLOURS[j], ms=7, lw=1.6, mec="white",
               label=NICE[j])
    a.set_xlabel("time into the run (min)")
    a.set_ylabel("absorbance at 600 nm (FXL)")
    a.set_title("(a) Repeat fills, same juice", loc="left",
                fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=8)

    b = ax[1]
    w = 0.26
    for i, (j, d) in enumerate(juices.items()):
        pct = 100 * d["between"] / np.abs(d["A"])
        b.bar(np.arange(len(CH)) + (i - 1) * w, pct, w, color=COLOURS[j],
              alpha=0.85, label=NICE[j])
    b.set_xticks(np.arange(len(CH))); b.set_xticklabels(CH, fontsize=7)
    b.set_ylabel("between-fill SD (% of A)")
    b.set_yscale("log")
    b.set_title("(b) Reproducibility by channel", loc="left",
                fontweight="bold", fontsize=10)
    b.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGDIR / f"{stem}_fig4_repeat.png", dpi=200, bbox_inches="tight")

    # ---- fig 5 : source spectrum before and after the LED change ----
    fig, ax = plt.subplots(1, 2, figsize=(11.0, 4.2))
    k = CH.index("FXL")
    a = ax[0]
    a.semilogy(WL, BEFORE, "o--", color="#9aa0a6", ms=5, lw=1.6, mec="white",
               label="20:06  before (no cuvette)")
    a.semilogy(WL, ref, "o-", color="#2C6EBB", ms=5, lw=1.8, mec="white",
               label="20:23  after (water blank)")
    a.axhline(MIN_BLANK, color="#C0392B", lw=1.3, ls=":")
    a.text(410, MIN_BLANK * 1.15, f"{MIN_BLANK}-count usability floor",
           color="#C0392B", fontsize=7.5)
    a.set_xlabel("channel peak wavelength (nm)")
    a.set_ylabel("blank counts (log scale)")
    a.set_title("(a) Source before and after", loc="left",
                fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=8)

    b = ax[1]
    b.plot(WL, BEFORE / BEFORE[k], "o--", color="#9aa0a6", ms=5, lw=1.6,
           mec="white", label="before")
    b.plot(WL, ref / ref[k], "o-", color="#2C6EBB", ms=5, lw=1.8,
           mec="white", label="after")
    b.set_xlabel("channel peak wavelength (nm)")
    b.set_ylabel("counts relative to FXL (600 nm)")
    b.set_title("(b) Normalised — the shape changed too", loc="left",
                fontweight="bold", fontsize=10)
    b.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGDIR / f"{stem}_fig5_source.png", dpi=200, bbox_inches="tight")

    # ---- fig 6 : two-feature classifier space ----
    fig, a = plt.subplots(figsize=(5.6, 4.6))
    xk, yk = ("F1", "FXL"), ("FZ", "FXL")
    for j in juices:
        Rx, sx = table[xk][j]
        Ry, sy = table[yk][j]
        a.errorbar(Rx, Ry, xerr=5 * sx, yerr=5 * sy, fmt="o",
                   color=COLOURS[j], ms=11, mec="white", mew=1.4,
                   capsize=4, elinewidth=1.4, label=NICE[j])
        a.annotate(j, (Rx, Ry), textcoords="offset points", xytext=(13, 9),
                   fontsize=9, color=COLOURS[j], fontweight="bold")
    a.set_xlabel("A(405 nm) / A(600 nm)")
    a.set_ylabel("A(450 nm) / A(600 nm)")
    a.set_title("Dilution-invariant feature space\n(bars = 5x between-fill SD)",
                loc="left", fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=8, loc="center right")
    fig.tight_layout()
    fig.savefig(FIGDIR / f"{stem}_fig6_classifier.png", dpi=200,
                bbox_inches="tight")

    print(f"\nFigures written to {FIGDIR}/")


if __name__ == "__main__":
    main()
