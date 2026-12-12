"""
analyse_stray.py  -  stray-light run, 2026-11-24
-------------------------------------------------
Computes, per channel:
  f       stray-light fraction           f = (I_block - I_dark)/(I_blank - I_dark)
  A_max   ceiling set by stray light     A_max = -log10(f)
  A_floor ceiling set by detector noise  A_floor = -log10(3 s_dark /(I_blank - I_dark))
  A(neat orange) and whether it is on scale
plus blank drift and per-condition precision.

Usage:  python analysis/analyse_stray.py data/raw/<file>.csv
Licence: MIT
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

CH = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
WL = np.array([405,425,450,475,515,550,555,600,640,690,745,855], float)
FULL_SCALE = 60_000
RES = 0.1                      # smallest increment the library reports
INK = "#1f2328"


def groups(df, label):
    """Mean, SD and n for one label."""
    r = df[df.label == label][CH].astype(float)
    return r.mean().values, (r.std(ddof=1).values if len(r) > 1 else np.zeros(len(CH))), len(r)


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "sl.csv")
    df = pd.read_csv(path)
    df["label"] = df["label"].fillna("").astype(str).str.strip()
    df["t"] = pd.to_datetime(df["pc_time"])
    df["sec"] = (df.t - df.t.iloc[0]).dt.total_seconds()

    dark,  s_dark,  n_d = groups(df, "dark")
    amb,   s_amb,   _   = groups(df, "amb_lidoff")
    blk,   s_blk,   _   = groups(df, "block_cuv")
    bled,  s_bled,  _   = groups(df, "block_led")
    org,   s_org,   _   = groups(df, "neat_orange")

    # two blank clusters: first and last
    b = df[df.label == "blank"].sort_values("sec")
    cut = b.sec.min() + 0.5 * (b.sec.max() - b.sec.min())
    b1 = b[b.sec < cut][CH].astype(float)
    b2 = b[b.sec >= cut][CH].astype(float)
    blank1, blank2 = b1.mean().values, b2.mean().values
    blank = 0.5 * (blank1 + blank2)
    net_blank = blank - dark

    print(f"\nFile: {path.name}   rows {len(df)}   "
          f"gain {df.gain.iloc[-1]:.0f}  ATIME {df.atime.iloc[-1]}  "
          f"ASTEP {df.astep.iloc[-1]}  full scale {FULL_SCALE:,}\n")

    # ---------- 1. the conditions ----------
    hdr = f"{'condition':14s}" + "".join(f"{c:>9s}" for c in CH)
    print("=" * len(hdr)); print("MEAN COUNTS"); print("=" * len(hdr))
    print(hdr); print("-" * len(hdr))
    for name, v in (("dark", dark), ("amb_lidoff", amb), ("block_cuv", blk),
                    ("block_led", bled), ("neat_orange", org),
                    ("blank (start)", blank1), ("blank (end)", blank2)):
        print(f"{name:14s}" + "".join(f"{x:9.2f}" for x in v))

    # ---------- 2. stray light ----------
    num = blk - dark
    f = num / net_blank
    print("\n" + "=" * 78)
    print("STRAY LIGHT   f = (I_block_cuv - I_dark) / (I_blank - I_dark)")
    print("=" * 78)
    print(f"{'':14s}" + "".join(f"{c:>9s}" for c in CH))
    print(f"{'numerator':14s}" + "".join(f"{x:9.2f}" for x in num))
    print(f"{'f':14s}" + "".join(f"{x:9.1e}" for x in f))
    neg = num <= 0
    print(f"\nChannels where I_block <= I_dark (f not measurable, f <= 0): "
          f"{[c for c, m in zip(CH, neg) if m]}")

    # upper bound: 3 sigma of the blocked reading, or the resolution, whichever is larger
    bound_counts = np.maximum(3 * s_blk, RES)
    f_bound = bound_counts / net_blank
    A_max_bound = -np.log10(f_bound)
    print(f"\n{'3s or res':14s}" + "".join(f"{x:9.2f}" for x in bound_counts))
    print(f"{'f upper bnd':14s}" + "".join(f"{x:9.1e}" for x in f_bound))
    print(f"{'A_max >':14s}" + "".join(f"{x:9.2f}" for x in A_max_bound))

    # ---------- 3. noise-limited ceiling ----------
    floor = np.maximum(3 * s_dark, RES)
    A_floor = -np.log10(floor / net_blank)
    print("\n" + "=" * 78)
    print("DETECTOR-NOISE CEILING   A_floor = -log10( max(3 s_dark, resolution) / I_blank_net )")
    print("=" * 78)
    print(f"{'s_dark':14s}" + "".join(f"{x:9.3f}" for x in s_dark))
    print(f"{'floor cts':14s}" + "".join(f"{x:9.2f}" for x in floor))
    print(f"{'A_floor':14s}" + "".join(f"{x:9.2f}" for x in A_floor))

    # ---------- 3b. PRACTICAL ceiling ----------
    # The absolute ceiling above assumes you can trust a net reading of a
    # fraction of a count. You cannot: the dark offset is itself 0-4 counts
    # and differs per channel, so a net of 0.1 counts is the difference of
    # two similar small numbers. Require NET_MIN net counts for a quoted
    # absorbance; at 0.1-count resolution that keeps the counting error in A
    # below about 0.005 AU.
    NET_MIN = 10.0
    A_prac = -np.log10(NET_MIN / net_blank)
    print("\n" + "=" * 78)
    print(f"PRACTICAL CEILING   net counts must exceed {NET_MIN:.0f}")
    print("=" * 78)
    print(f"{'A_practical':14s}" + "".join(f"{x:9.2f}" for x in A_prac))

    # ---------- 4. neat orange ----------
    net_org = org - dark
    T_org = np.clip(net_org, 1e-12, None) / net_blank
    A_org = -np.log10(T_org)
    on_scale = net_org >= NET_MIN
    print("\n" + "=" * 78)
    print("NEAT ORANGE   the darkest real sample")
    print("=" * 78)
    print(f"{'net counts':14s}" + "".join(f"{x:9.2f}" for x in net_org))
    print(f"{'T':14s}" + "".join(f"{x:9.1e}" for x in T_org))
    print(f"{'A':14s}" + "".join(f"{x:9.2f}" for x in A_org))
    print(f"{'usable?':14s}" + "".join(f"{'  yes' if m else '   NO':>9s}"
                                       for m in on_scale))
    print(f"\n  'NO' means the net reading is below {NET_MIN:.0f} counts, so the "
          f"absorbance is a lower bound,")
    print("  not a measurement. Dilute to bring those channels on scale.")

    # ---------- 5. ambient ----------
    print("\n" + "=" * 78)
    print("AMBIENT LIGHT   lid off vs lid on, LED off")
    print("=" * 78)
    leak = amb - dark
    print(f"{'leak counts':14s}" + "".join(f"{x:9.2f}" for x in leak))
    print(f"{'as % blank':14s}" + "".join(f"{100*x:9.4f}" for x in leak/net_blank))
    print(f"{'as dA':14s}" + "".join(f"{x:9.4f}"
          for x in np.log10(1 + leak/net_blank)))

    # ---------- 6. block_led control ----------
    print("\n" + "=" * 78)
    print("CONTROL: block_led  (card over the LED bore)")
    print("=" * 78)
    ratio = (bled - dark) / net_blank
    print(f"{'as frac blk':14s}" + "".join(f"{x:9.4f}" for x in ratio))
    if np.median(ratio) > 0.5:
        print("\n  *** CONTROL FAILED: block_led reads "
              f"{100*np.median(ratio):.0f} % of the blank. The card did not")
        print("      block the beam. This line carries no information; discard it.")

    # ---------- 7. blank drift ----------
    print("\n" + "=" * 78)
    print("BLANK DRIFT   first cluster vs last, cuvette never moved")
    print("=" * 78)
    drift = 100 * (blank2 - blank1) / blank1
    dt = b.sec.max() - b.sec.min()
    print(f"{'drift %':14s}" + "".join(f"{x:9.3f}" for x in drift))
    print(f"\nover {dt/60:.1f} min   mean |drift| = {np.abs(drift).mean():.3f} %"
          f"   -> dA = {np.log10(1+np.abs(drift).mean()/100):.5f} AU")

    # ---------- 8. precision ----------
    print("\n" + "=" * 78)
    print("PRECISION within each condition   (n = 5)")
    print("=" * 78)
    for name in ("dark", "amb_lidoff", "block_cuv", "neat_orange", "blank"):
        m, s, n = groups(df, name)
        rel = 100 * s / np.where(m > 0, m, np.nan)
        print(f"  {name:12s} n={n}  mean SD {np.nanmean(s):8.3f} counts   "
              f"median rel SD {np.nanmedian(rel):6.2f} %")

    # ---------- 9. LED warm-up ----------
    # Every row with the LED on and a full-brightness reading is a blank,
    # whatever its label - the "swap" rows between conditions included.
    # Together they trace the lamp's warm-up.
    fxl_blank = blank[CH.index("FXL")]
    lit = df[(df.led == 1) &
             (df["FXL"].astype(float) > 0.97 * fxl_blank)].sort_values("sec")
    print("\n" + "=" * 78)
    print("LED WARM-UP   every full-brightness reading, whatever its label")
    print("=" * 78)
    if len(lit) > 3:
        t0 = lit.sec.min()
        rel = 100 * (lit["FXL"].astype(float) / lit["FXL"].astype(float).iloc[0] - 1)
        print(f"  {len(lit)} readings over {(lit.sec.max()-t0)/60:.1f} min")
        print(f"  FXL rose {rel.iloc[-1]:+.2f} % from the first to the last")
        half = lit[lit.sec < t0 + 180]["FXL"].astype(float)
        rest = lit[lit.sec >= t0 + 180]["FXL"].astype(float)
        if len(half) > 1 and len(rest) > 1:
            print(f"  first 3 min: {100*(half.max()/half.min()-1):+.2f} %   "
                  f"after 3 min: {100*(rest.max()/rest.min()-1):+.2f} %")

    plots(dark, s_dark, blank, net_blank, blk, org, amb, A_prac, A_org,
          on_scale, blank1, blank2, lit, path)


def plots(dark, s_dark, blank, net_blank, blk, org, amb, A_prac, A_org,
          on_scale, blank1, blank2, lit, path):
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK,
                         "axes.labelcolor": INK, "text.color": INK,
                         "xtick.color": INK, "ytick.color": INK,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "white"})
    out = Path("analysis/figures"); out.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(1, 3, figsize=(15.0, 4.1))

    a = ax[0]
    a.semilogy(WL, np.clip(net_blank, 1e-2, None), "o-", color="#2C6EBB",
               ms=5, lw=1.8, mec="white", label="blank (water)")
    a.semilogy(WL, np.clip(org - dark, 1e-2, None), "o-", color="#D4442B",
               ms=5, lw=1.8, mec="white", label="neat orange")
    a.semilogy(WL, np.clip(amb - dark, 1e-2, None), "s--", color="#7B3F9E",
               ms=4, lw=1.4, mec="white", label="ambient, lid off")
    a.semilogy(WL, np.clip(dark, 1e-2, None), "^--", color="#8b9096",
               ms=4, lw=1.4, mec="white", label="dark (LED off)")
    a.semilogy(WL, np.clip(blk, 1e-2, None), "v-", color="#1f2328",
               ms=6, lw=2.0, mec="white", label="blocked cuvette")
    a.set_xlabel("channel peak wavelength (nm)")
    a.set_ylabel("net counts (log scale)")
    a.set_title("(a) Every light path, measured", loc="left",
                fontweight="bold", fontsize=10)
    a.legend(frameon=False, fontsize=7.5)

    b = ax[1]
    b.plot(WL, A_prac, "o-", color="#2E7D52", ms=5, lw=1.8, mec="white",
           label="usable ceiling (net > 10 counts)")
    ok = np.array(on_scale)
    b.scatter(WL[ok], np.array(A_org)[ok], c="#D4442B", s=60, zorder=5,
              edgecolor="white", label="neat orange, measured")
    b.scatter(WL[~ok], np.array(A_org)[~ok], c="white", s=60, zorder=5,
              edgecolor="#8b9096", linewidth=1.4,
              label="neat orange, lower bound only")
    b.axhspan(2.0, 2.4, color="#FFD24A", alpha=0.25, zorder=0)
    b.text(410, 2.2, "yesterday's assumed ceiling", fontsize=7, color="#8a6400",
           va="center")
    b.set_xlabel("channel peak wavelength (nm)")
    b.set_ylabel("absorbance (AU)")
    b.set_title("(b) Usable ceiling vs the darkest sample", loc="left",
                fontweight="bold", fontsize=10)
    b.legend(frameon=False, fontsize=7.5, loc="lower right")

    c = ax[2]
    if len(lit) > 3:
        t = (lit.sec - lit.sec.min()) / 60
        y = 100 * (lit["FXL"].astype(float) / lit["FXL"].astype(float).iloc[0] - 1)
        c.plot(t, y, "o", ms=5, color="#C8780A", mec="white")
        c.axhline(0, color=INK, lw=0.8, ls="--")
        c.set_xlabel("minutes after the LED was switched on")
        c.set_ylabel("FXL counts, % change")
        c.set_title("(c) LED warm-up", loc="left", fontweight="bold", fontsize=10)

    fig.tight_layout()
    fig.savefig(out / f"{path.stem}_stray.png", dpi=200, bbox_inches="tight")
    print(f"\nSaved {out}/{path.stem}_stray.png")


if __name__ == "__main__":
    main()
