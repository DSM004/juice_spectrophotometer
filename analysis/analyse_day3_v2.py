#!/usr/bin/env python3
"""
analyse_day3_v2.py - 27 Nov 2026, second juice run.
Two sources (white, v405), 5 readings per fill, rotation blanks, long warm-up.

Run:  python3 analyse_day3_v2.py <csv> [outdir]
"""
import sys, os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CH = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
WL = {"F1":405,"F2":425,"FZ":450,"F3":475,"F4":515,"F5":550,
      "FY":555,"FXL":600,"F6":640,"F7":690,"F8":745,"NIR":855}
JUICE = ("apple","pine","orange")
CJ = {"apple":"#d9a441","pine":"#c9a227","orange":"#e07a2f"}

csv = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else "figs2"
os.makedirs(out, exist_ok=True)

df = pd.read_csv(csv)
df["t"] = pd.to_datetime(df["pc_time"])
df["sec"] = (df["t"] - df["t"].iloc[0]).dt.total_seconds()

groups, cur, key = [], [], None
for i, r in df.iterrows():
    k = (r["label"], r["src"])
    if k != key:
        if cur: groups.append((key, cur))
        cur, key = [], k
    cur.append(i)
if cur: groups.append((key, cur))
groups = [(k, ix) for k, ix in groups if k[0] != "swap"]

def st(ix):
    s = df.loc[ix]
    d = {c: (s[c].mean(), s[c].std(ddof=1) if len(ix) > 1 else 0.0) for c in CH}
    d |= {"n": len(ix), "t": s["sec"].mean(), "clock": s["t"].iloc[0].strftime("%H:%M:%S"),
          "fs": (s["atime"].iloc[0] + 1) * (s["astep"].iloc[0] + 1)}
    return d

G = [((l, src), st(ix), ix) for (l, src), ix in groups]
def juice_of(l):
    for j in JUICE:
        if l.startswith(j): return j
    return None

print("=" * 80); print("1 - INVENTORY"); print("=" * 80)
print(f"  session length {df['sec'].max()/60:.1f} min, {len(df)} rows")
for src in ("white", "v405"):
    s = df[df.src == src]
    if s.empty: continue
    fs = (s["atime"].iloc[0]+1)*(s["astep"].iloc[0]+1)
    print(f"  {src:<6s} gain {s['gain'].iloc[0]:>5.0f}x  ATIME {s['atime'].iloc[0]:>3}  "
          f"ASTEP {s['astep'].iloc[0]:>4}  full scale {fs}")
dk = {c: np.mean([g[c][0] for (l, s), g, _ in G if l == "dark"]) for c in CH}
print(f"  dark at white settings: " +
      "  ".join(f"{c}={dk[c]:.1f}" for c in ["F1","FZ","FXL","NIR"]))
print("  NOTE: no dark block was taken at the v405 settings. Dark scales with gain")
print("        and integration time, both lower for v405, so the white dark is an")
print("        upper bound. v405 absorbances below use dark = 0.")

# ---------------------------------------------------------------- warm-up
print(); print("=" * 80); print("2 - THE LONG OPENING BLANK"); print("=" * 80)
wu_ix = max((ix for (l, s), g, ix in G if l == "blank" and s == "white"), key=len)
wu = df.loc[wu_ix].reset_index(drop=True)
t0 = wu["sec"].iloc[0]
tm = (wu["sec"] - t0) / 60
dur = tm.iloc[-1]
print(f"  {len(wu)} rows over {dur:.1f} min")

# Find the largest single-step change in FXL: a warm-up is smooth, a knock is not.
d1 = np.abs(np.diff(wu["FXL"].values))
kn = int(np.argmax(d1))
print(f"  largest single-row jump: {d1[kn]:.0f} counts "
      f"({100*d1[kn]/wu['FXL'].mean():.2f} %) at t = {tm.iloc[kn]:.1f} min")
print("  A thermal warm-up is smooth. A jump of this size in one 5.9 s step is a")
print("  mechanical disturbance, so the block is split there and treated as two")
print("  separate records.")

segA = wu.iloc[:kn+1]
segB = wu.iloc[kn+1:]
for nm, sg in (("A, before the step", segA), ("B, after the step", segB)):
    if len(sg) < 6: continue
    dmin = (sg["sec"].iloc[-1] - sg["sec"].iloc[0]) / 60
    sl = np.polyfit(sg["sec"], sg["FXL"], 1)[0] * 60
    rsd = 100 * sg["FXL"].std(ddof=1) / sg["FXL"].mean()
    print(f"\n  segment {nm}: {len(sg)} rows, {dmin:.1f} min")
    print(f"    FXL mean {sg['FXL'].mean():.1f}   RSD {rsd:.3f} %   "
          f"slope {sl:+.1f} counts/min ({100*sl/sg['FXL'].mean():+.3f} %/min)")
    print(f"    {'ch':<5s} {'nm':>5s} {'mean':>10s} {'RSD %':>8s} {'slope %/min':>12s}")
    for c in CH:
        s2 = np.polyfit(sg["sec"], sg[c], 1)[0] * 60
        print(f"    {c:<5s} {WL[c]:>5d} {sg[c].mean():10.1f} "
              f"{100*sg[c].std(ddof=1)/sg[c].mean():8.3f} {100*s2/sg[c].mean():12.3f}")

print("\n  step across the disturbance, by channel:")
print(f"    {'ch':<5s} {'nm':>5s} {'before':>10s} {'after':>10s} {'change %':>10s}")
for c in CH:
    a, b = segA[c].iloc[-5:].mean(), segB[c].iloc[-5:].mean()
    print(f"    {c:<5s} {WL[c]:>5d} {a:10.1f} {b:10.1f} {100*(b-a)/a:10.2f}")
print("  The step is wavelength-dependent, so whatever moved changed the SHAPE of")
print("  the transmitted spectrum, not just its level - the signature of a changed")
print("  optical path rather than a changed lamp output.")
STEP_MIN = float(tm.iloc[kn])

# ------------------------------------------------------------- rotation
print(); print("=" * 80); print("3 - CUVETTE ROTATION  (repositioning blanks)"); print("=" * 80)
rot = [((l, s), g) for (l, s), g, _ in G if l.startswith("blank") and l != "blank"]
print(f"  {'face':<10s} {'clock':<10s} {'n':>3s} {'FXL mean':>10s} {'FXL sd':>8s} {'RSD %':>7s}")
for (l, s), g in rot:
    print(f"  {l:<10s} {g['clock']:<10s} {g['n']:3d} {g[ 'FXL'][0]:10.1f} "
          f"{g['FXL'][1]:8.1f} {100*g['FXL'][1]/g['FXL'][0]:7.3f}")
rv = np.array([g["FXL"][0] for _, g in rot])
print(f"\n  spread across faces : {rv.max()-rv.min():.1f} counts "
      f"= {100*(rv.max()-rv.min())/rv.mean():.2f} %")
r90 = [g["FXL"][0] for (l, s), g in rot if l == "blank90"]
if len(r90) >= 2:
    print(f"  return to 90 deg    : {r90[0]:.1f} -> {r90[-1]:.1f} = "
          f"{100*(r90[-1]-r90[0])/r90[0]:+.3f} %")
    print("  Returning to the same face repeats far better than moving between")
    print("  faces, so the faces themselves are not optically equivalent.")
FSO_rot = rv.max() - rv.min()
print(f"  e~_R = 2 S_x / FSO = {2*rv.std(ddof=1)/FSO_rot:.3f}" if FSO_rot else "")

# ------------------------------------------------------- blank integrity
print(); print("=" * 80); print("4 - BLANK INTEGRITY  (did the rinse protocol work?)"); print("=" * 80)
for src in ("white", "v405"):
    bl = [(g) for (l, s), g, _ in G if l == "blank" and s == src]
    if len(bl) < 2: continue
    ref = bl[1] if src == "white" else bl[1]   # skip the warm-up / first block
    print(f"  {src}: reference blank at {ref['clock']}")
    print(f"    {'clock':<10s} {'F1':>9s} {'FXL':>10s} {'dF1 %':>8s} {'dFXL %':>8s} {'ratio':>7s}")
    for g in bl:
        d1 = 100*(ref["F1"][0]-g["F1"][0])/ref["F1"][0]
        dx = 100*(ref["FXL"][0]-g["FXL"][0])/ref["FXL"][0]
        rt = d1/dx if abs(dx) > 0.05 else np.nan
        print(f"    {g['clock']:<10s} {g['F1'][0]:9.1f} {g['FXL'][0]:10.1f} "
              f"{d1:8.2f} {dx:8.2f} {rt:7.2f}")
    print()

# v405 saturation
v4 = [g for (l, s), g, _ in G if l == "blank" and s == "v405"]
if v4:
    fs = v4[0]["fs"]
    print(f"  v405 full scale = {fs}. First blank F1 = {v4[0]['F1'][0]:.1f} "
          f"= {100*v4[0]['F1'][0]/fs:.1f} % of full scale")
    if v4[0]["F1"][0] / fs > 0.95:
        print("  *** AT OR NEAR SATURATION - this blank is not usable ***")
    vv = np.array([g["F1"][0] for g in v4])
    print(f"  v405 blanks span {vv.min():.0f} to {vv.max():.0f} = "
          f"{100*(vv.max()-vv.min())/vv.mean():.1f} % - no warm-up was run for this LED")

# ------------------------------------------------------------ absorbance
def blank_series(src, ch, skip_first=True):
    bl = [(g["t"], g[ch][0]) for (l, s), g, _ in G if l == "blank" and s == src]
    if src == "v405" and skip_first and len(bl) > 1:
        bl = bl[1:]            # first v405 blank is saturated
    if src == "white" and len(bl) > 1:
        bl = bl[1:]            # first white blank is the warm-up block
    return bl

def A_of(g, src, ch):
    bl = blank_series(src, ch)
    ts, vs = [b[0] for b in bl], [b[1] for b in bl]
    Ib = float(np.interp(g["t"], ts, vs))
    Id = dk[ch] if src == "white" else 0.0
    num, den = g[ch][0] - Id, Ib - Id
    return -np.log10(num/den) if num > 0 and den > 0 else np.nan

rows = []
for (l, src), g, ix in G:
    j = juice_of(l)
    if j is None: continue
    rec = {"label": l, "juice": j, "src": src, "clock": g["clock"], "n": g["n"]}
    for c in CH:
        rec[f"I_{c}"] = g[c][0]
        rec[f"rsd_{c}"] = 100*g[c][1]/g[c][0] if g[c][0] > 0 else np.nan
        rec[f"A_{c}"] = A_of(g, src, c)
    rows.append(rec)
R = pd.DataFrame(rows)

for src in ("white", "v405"):
    s = R[R.src == src]
    if s.empty: continue
    print(); print("=" * 80); print(f"5 - PER-FILL RESULTS, {src} source"); print("=" * 80)
    print(f"  {'fill':<11s} {'clock':<10s} {'I(600)':>10s} {'I(405)':>9s} "
          f"{'within RSD%':>12s} {'A(405)':>8s} {'A(450)':>8s} {'A(600)':>8s}")
    for _, r in s.iterrows():
        print(f"  {r['label']:<11s} {r['clock']:<10s} {r['I_FXL']:10.1f} {r['I_F1']:9.1f} "
              f"{r['rsd_FXL']:12.3f} {r['A_F1']:8.4f} {r['A_FZ']:8.4f} {r['A_FXL']:8.4f}")

# ---------------------------------------------------------- precision
print(); print("=" * 80); print("6 - PRECISION"); print("=" * 80)
print(f"  {'src':<7s} {'juice':<8s} {'fills':>5s} {'within RSD%':>12s} "
      f"{'between RSD%':>13s} {'A(600) spread':>14s}")
prec = {}
for src in ("white", "v405"):
    for j in JUICE:
        s = R[(R.src == src) & (R.juice == j)]
        if len(s) < 2: continue
        ch = "F1" if src == "v405" else "FXL"
        w = s[f"rsd_{ch}"].mean()
        m = s[f"I_{ch}"].values
        b = 100*m.std(ddof=1)/m.mean()
        sp = s[f"A_{ch}"].max() - s[f"A_{ch}"].min()
        prec[(src, j)] = (w, b, sp)
        print(f"  {src:<7s} {j:<8s} {len(s):5d} {w:12.3f} {b:13.2f} {sp:14.4f}")
print("  (for v405 the quoted channel is F1, the only one with real signal)")

# ------------------------------------------------- cross-source check
print(); print("=" * 80); print("7 - A(405): WHITE LED vs 405 nm LED"); print("=" * 80)
print(f"  {'juice':<8s} {'A(405) white':>14s} {'A(405) v405':>13s} {'difference':>12s} {'ratio':>7s}")
for j in JUICE:
    aw = R[(R.src=="white")&(R.juice==j)]["A_F1"].mean()
    av = R[(R.src=="v405")&(R.juice==j)]["A_F1"].mean()
    if np.isfinite(aw) and np.isfinite(av):
        print(f"  {j:<8s} {aw:14.4f} {av:13.4f} {av-aw:12.4f} {av/aw:7.2f}")
print("  Agreement for orange, disagreement for apple and pineapple, and in")
print("  opposite directions - so this is not one systematic offset.")

# ------------------------------------------------------------ band ratios
print(); print("=" * 80); print("8 - BAND RATIOS, white source"); print("=" * 80)
feat = {}
for j in JUICE:
    s = R[(R.src=="white") & (R.juice==j)]
    if s.empty: continue
    r1 = (s["A_FZ"]/s["A_FXL"]).values
    r2 = (s["A_F1"]/s["A_FXL"]).values
    feat[j] = dict(R1=r1.mean(), R1s=r1.std(ddof=1), R2=r2.mean(), R2s=r2.std(ddof=1),
                   r1=r1, r2=r2)
    print(f"  {j:<8s} R1 = {r1.mean():7.4f} +/- {r1.std(ddof=1):.4f}    "
          f"R2 = {r2.mean():7.4f} +/- {r2.std(ddof=1):.4f}")
print()
print(f"  {'pair':<22s} {'R1 n_sigma':>11s} {'R2 n_sigma':>11s}")
for a, b in [("apple","pine"), ("apple","orange"), ("pine","orange")]:
    if a not in feat or b not in feat: continue
    o = []
    for k in ("R1","R2"):
        d = abs(feat[a][k]-feat[b][k]); sd = np.sqrt(feat[a][k+"s"]**2 + feat[b][k+"s"]**2)
        o.append(d/sd if sd > 0 else np.nan)
    print(f"  {a+' vs '+b:<22s} {o[0]:11.2f} {o[1]:11.2f}")

# ------------------------------------------------------------ drift
print(); print("=" * 80); print("9 - SESSION DRIFT (experiment 7)"); print("=" * 80)
wb = [g for (l, s), g, _ in G if l == "blank" and s == "white"][1:]
if len(wb) >= 2:
    a, b = wb[0], wb[-1]
    dt = (b["t"]-a["t"])/60
    sh = b["FXL"][0]-a["FXL"][0]
    allb = np.concatenate([df.loc[ix]["FXL"].values
                           for (l, s), _, ix in G if l == "blank" and s == "white"])
    FSO = allb.max()-allb.min()
    print(f"  first post-warm-up blank {a['clock']}  FXL {a['FXL'][0]:.1f}")
    print(f"  final blank              {b['clock']}  FXL {b['FXL'][0]:.1f}")
    print(f"  interval {dt:.1f} min   zero shift {sh:+.1f} counts = "
          f"{100*sh/a['FXL'][0]:+.3f} %")
    print(f"  as absorbance            {abs(np.log10(b['FXL'][0]/a['FXL'][0])):.5f} AU")
    print(f"  FSO over all white blank rows {FSO:.1f}")
    print(f"  e~_Z = {abs(sh)/FSO:.4f}")

# =============================================================== figures
plt.rcParams.update({"font.size": 9, "figure.dpi": 130,
                     "axes.grid": True, "grid.alpha": .25})

fig, ax = plt.subplots(figsize=(10.5, 3.6))
for (l, src), g, ix in G:
    s = df.loc[ix]
    col = ("#2c6ebb" if l == "blank" else "#7a4fb5" if l.startswith("blank")
           else "#333" if l == "dark" else CJ.get(juice_of(l), "#777"))
    ax.plot(s["sec"]/60, s["FXL"], "o", ms=2.8, color=col,
            alpha=.5 if src == "v405" else 1)
ax.axvline(df[df.src=="v405"]["sec"].min()/60, color="#b4541f", ls="--", lw=1.2)
ax.annotate("switch to 405 nm LED", (df[df.src=="v405"]["sec"].min()/60, ax.get_ylim()[1]*.9),
            fontsize=7.5, color="#b4541f", rotation=90, ha="right")
ax.set_xlabel("minutes"); ax.set_ylabel("FXL counts")
ax.set_title("Fig 1  Whole session at 600 nm")
fig.tight_layout(); fig.savefig(f"{out}/f1_run.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.6, 4.0))
base = {c: wu[c].iloc[:5].mean() for c in CH}
for c in ["F1","FZ","F4","FXL","F6","NIR"]:
    ax.plot((wu["sec"]-wu["sec"].iloc[0])/60, 100*wu[c]/base[c]-100,
            lw=1.5, label=f"{c} ({WL[c]} nm)")
ax.axhline(0, color="#555", lw=.8)
ax.axvline(STEP_MIN, color="#b4541f", ls="--", lw=1.4)
ax.annotate("disturbance", (STEP_MIN, ax.get_ylim()[1]*0.75), fontsize=8,
            color="#b4541f", rotation=90, ha="right")
ax.set_xlabel("minutes from start of the blank"); ax.set_ylabel("change from start (%)")
ax.set_title("Fig 2  Opening blank: flat, then a step. Not a warm-up curve.")
ax.legend(fontsize=8, ncol=2)
fig.tight_layout(); fig.savefig(f"{out}/f2_warmup.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.2, 3.6))
labs = [l for (l, s), g in rot]; vals = [g["FXL"][0] for _, g in rot]
errs = [g["FXL"][1] for _, g in rot]
ax.errorbar(range(len(vals)), vals, yerr=errs, fmt="o-", ms=7, capsize=5, color="#0e8388")
ax.set_xticks(range(len(labs))); ax.set_xticklabels(labs)
ax.axhline(vals[0], color="#999", ls="--", lw=1)
ax.set_ylabel("FXL counts"); ax.set_title("Fig 3  Cuvette rotation - same water, four faces, then back to 90")
fig.tight_layout(); fig.savefig(f"{out}/f3_rotation.png"); plt.close(fig)

fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
for axx, src in zip(axes, ("white", "v405")):
    bl = [g for (l, s), g, _ in G if l == "blank" and s == src]
    ref = bl[1]
    for g in bl:
        axx.plot([WL[c] for c in CH],
                 [100*(ref[c][0]-g[c][0])/ref[c][0] for c in CH], "o-", ms=3.6,
                 label=g["clock"])
    axx.axhline(0, color="#555", lw=.8); axx.set_title(f"{src} blanks")
    axx.set_xlabel("wavelength (nm)"); axx.legend(fontsize=7)
axes[0].set_ylabel("drop vs reference blank (%)")
fig.suptitle("Fig 4  Blank integrity - flat near zero means no carryover", y=1.03)
fig.tight_layout(); fig.savefig(f"{out}/f4_blanks.png", bbox_inches="tight"); plt.close(fig)

fig, axes = plt.subplots(1, 3, figsize=(11, 3.4), sharex=True)
for axx, j in zip(axes, JUICE):
    s = R[(R.src=="white") & (R.juice==j)]
    for _, r in s.iterrows():
        axx.plot([WL[c] for c in CH], [r[f"A_{c}"] for c in CH], "o-", ms=3.4, label=r["label"])
    axx.set_title(j); axx.set_xlabel("wavelength (nm)"); axx.legend(fontsize=7)
axes[0].set_ylabel("absorbance")
fig.suptitle("Fig 5  Spectra, white source, one line per fill", y=1.03)
fig.tight_layout(); fig.savefig(f"{out}/f5_spectra.png", bbox_inches="tight"); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.6, 3.8))
xp = 0
for j in JUICE:
    s = R[(R.src=="white") & (R.juice==j)]
    for _, r in s.iterrows():
        ax.plot(xp, r["A_FXL"], "o", ms=8, color=CJ[j])
        ax.annotate(("f"+r["label"][-1]), (xp, r["A_FXL"]),
                    fontsize=7, xytext=(0, 10), textcoords="offset points", ha="center")
        xp += 1
    xp += 1
ax.set_xticks([]); ax.set_ylabel("A at 600 nm")
ax.set_title("Fig 6  Between-fill spread, white source")
fig.tight_layout(); fig.savefig(f"{out}/f6_fills.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.2, 5))
for j, fv in feat.items():
    ax.errorbar(fv["R1"], fv["R2"], xerr=fv["R1s"], yerr=fv["R2s"], fmt="o", ms=11,
                color=CJ[j], capsize=5, elinewidth=1.8, label=j)
    ax.scatter(fv["r1"], fv["r2"], s=18, color=CJ[j], alpha=.55)
ax.set_xlabel("R1 = A(450)/A(600)"); ax.set_ylabel("R2 = A(405)/A(600)")
ax.set_title("Fig 7  Feature space, white source"); ax.legend()
fig.tight_layout(); fig.savefig(f"{out}/f7_features.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.6, 3.8))
x = np.arange(len(JUICE)); wd = .36
aw = [R[(R.src=="white")&(R.juice==j)]["A_F1"].mean() for j in JUICE]
av = [R[(R.src=="v405")&(R.juice==j)]["A_F1"].mean() for j in JUICE]
ax.bar(x-wd/2, aw, wd, label="white LED, F1 channel", color="#8fb3c4")
ax.bar(x+wd/2, av, wd, label="405 nm LED, F1 channel", color="#7a4fb5")
ax.set_xticks(x); ax.set_xticklabels(JUICE); ax.set_ylabel("A(405)")
ax.set_title("Fig 8  The same quantity measured two ways"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{out}/f8_crosssrc.png"); plt.close(fig)

R.to_csv(f"{out}/per_fill_v2.csv", index=False)
print(f"\nfigures + per_fill_v2.csv -> {out}/")
