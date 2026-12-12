#!/usr/bin/env python3
"""
2026-12-08_1749_C7_Calibration_1_rerun_tuned_gain_analysis.py

Analysis of the 8 December re-run with retuned gains (Build B):
white AS7343 128x -> 64x, TSL2591 9876x -> 428x, dark logged at every
source, descending concentration series only.

Labels: 'b' or 'blank' alone = water blank.  'b' followed by a number
= blackcurrant.  'o' = orange, 'p' = pineapple.

Figures are written as SVG for editing in Inkscape.

Usage: python3 <this file> [run.csv]
"""
import sys, os, re, math, itertools
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

CSV = sys.argv[1] if len(sys.argv) > 1 else \
      "2026-12-08_1749_C7_Calibration_1_rerun_tuned_gain.csv"
OUT = os.path.splitext(os.path.basename(CSV))[0] + "_figs"
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"svg.fonttype": "none", "font.size": 9})

CH  = {"FZ": (450, "white"), "F4": (515, "white"), "FXL": (600, "white"),
       "F7": (690, "white"), "F1": (405, "v405"),  "F6": (640, "red")}
ALL = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
JUICE = {"o": "orange", "p": "pineapple", "b": "blackcurrant"}
SAT, TSL_SAT = 59000.0, 65000.0
# cuvettes that spilled during the run and held too little liquid
EXCLUDE = {("orange", 0.80), ("pineapple", 0.80)}

def load(path):
    d = pd.read_csv(path)
    d = d[d.F1 != "F1"].copy()
    for c in ALL + ["gain","temp_c","tsl_full","tsl_gain","tsl_ms"]:
        if c in d: d[c] = pd.to_numeric(d[c], errors="coerce")
    d["label"] = d["label"].fillna("").astype(str).str.strip()
    d["phase"] = d["phase"].astype(str).str.strip()
    d["src"]   = d["src"].astype(str).str.strip()
    d = d[d.label != "swap"]
    d["t"]   = pd.to_datetime(d["pc_time"])
    d["sec"] = (d.t - d.t.iloc[0]).dt.total_seconds()
    return d.dropna(subset=["FXL"]).reset_index(drop=True)

def parse(lab):
    """-> (kind, juice, c).  kind in {'blank','sample','other'}"""
    L = lab.lower()
    if L in ("b", "blank"): return "blank", None, np.nan
    m = re.fullmatch(r"([opb])\s*(\d{1,3})", L)
    if m: return "sample", JUICE[m.group(1)], int(m.group(2))/100.0
    return "other", None, np.nan

d = load(CSV)
_p = [parse(l) for l in d.label]
d["kind"]  = [x[0] for x in _p]
d["juice"] = [x[1] for x in _p]
d["c"]     = [x[2] for x in _p]

# ---- dark: pooled per physical source over the whole run --------------
dark = {}
for s, tag in (("white","dark_white"), ("v405","dark_v405"), ("red","dark_red")):
    g = d[d.src == tag]
    dark[s] = {c: (g[c].mean() if len(g) else 0.0) for c in ALL}
    if len(g):
        v = g[ALL].values.ravel(); v = v[np.isfinite(v)]
        print(f"dark {s:<6s} n={len(g):3d} rows  mean {v.mean():6.3f}  "
              f"max {v.max():6.2f} counts")

lit = d[d.phase == "lit"].copy()

def cgroups(x):
    g, cur = [], None
    for i, r in x.iterrows():
        k = (r.label, r.src)
        if k != cur: g.append([k, []]); cur = k
        g[-1][1].append(i)
    return g

# ---- time-interpolated blank per source -------------------------------
rows = []
for src in ("white", "v405", "red"):
    sub = lit[lit.src == src]
    G = cgroups(sub)
    bl = sorted((sub.loc[ix].sec.mean(), {c: sub.loc[ix][c].mean() for c in ALL})
                for k, ix in G if parse(k[0])[0] == "blank")
    if not bl: continue
    def b_at(t, c):
        if t <= bl[0][0]:  return bl[0][1][c]
        if t >= bl[-1][0]: return bl[-1][1][c]
        for A_, B_ in zip(bl, bl[1:]):
            if A_[0] <= t <= B_[0]:
                w = (t - A_[0])/(B_[0] - A_[0])
                return A_[1][c] + (B_[1][c] - A_[1][c])*w
    for k, ix in G:
        kind, juice, c = parse(k[0])
        if kind != "sample": continue
        s = lit.loc[ix]; t = s.sec.mean()
        rec = dict(juice=juice, c=c, label=k[0], src=src, sec=t, n=len(ix),
                   temp=s.temp_c.mean(), tsl=s.tsl_full.mean())
        for ch in ALL:
            Is, Ib, dk = s[ch].mean(), b_at(t, ch), dark[src][ch]
            num, den = Is - dk, Ib - dk
            rec["A_"+ch]   = -np.log10(num/den) if (num > 0 and den > 0) else np.nan
            rec["sat_"+ch] = bool(Is >= SAT or Ib >= SAT)
            rec["rsd_"+ch] = (s[ch].std(ddof=1)/s[ch].mean()*100
                              if len(ix) > 1 and s[ch].mean() > 0 else np.nan)
        rows.append(rec)
R = pd.DataFrame(rows)

# ---- one row per fill, each channel from its own source ---------------
idx = {s: R[R.src == s].set_index(["juice","c"]) for s in R.src.unique()}
F = []
for (juice, c), _ in R.groupby(["juice","c"]):
    r = dict(juice=juice, c=c)
    for ch, (wl, src) in CH.items():
        T = idx.get(src)
        if T is not None and (juice, c) in T.index:
            row = T.loc[(juice, c)]
            if isinstance(row, pd.DataFrame): row = row.iloc[0]
            r[f"A{wl}"]   = row["A_"+ch]
            r[f"sat{wl}"] = row["sat_"+ch]
            r[f"rsd{wl}"] = row["rsd_"+ch]
            if src == "white": r["sec"], r["temp"], r["tsl"] = row.sec, row.temp, row.tsl
    F.append(r)
F = pd.DataFrame(F).sort_values(["juice","c"]).reset_index(drop=True)
F["tsl_sat"] = F.tsl >= TSL_SAT
F["excluded"] = [ (j, cc) in EXCLUDE for j, cc in zip(F.juice, F.c) ]

print("\n" + "="*74); print("RUN SUMMARY"); print("="*74)
print(f"fills {len(F)}   juices {sorted(F.juice.unique())}   "
      f"duration {d.sec.max()/60:.1f} min   T {d.temp_c.min():.2f}-{d.temp_c.max():.2f} C")
print(f"excluded for spillage: {sorted(EXCLUDE)}")
for wl in (405,450,515,600,640,690):
    if f"sat{wl}" in F: print(f"  {wl} nm saturated in {int(F[f'sat{wl}'].sum())} fills")
print(f"  TSL saturated in {int(F.tsl_sat.sum())} fills")

# spill check: are the excluded points actually anomalous?
print("\nSPILL CHECK (are the 80 % points off the trend?)")
for j in ("orange","pineapple"):
    g = F[(F.juice == j)].sort_values("c")
    nb = g[~g.excluded].dropna(subset=["A450"])
    if len(nb) < 3: continue
    b1, b0 = np.polyfit(nb.c, nb.A450, 1)
    for _, r in g[g.excluded].iterrows():
        if np.isfinite(r.A450):
            print(f"  {j} {r.c*100:.0f} %: A450 = {r.A450:.3f}, "
                  f"trend predicts {b0+b1*r.c:.3f} "
                  f"({100*(r.A450-(b0+b1*r.c))/(b0+b1*r.c):+.0f} %)")

W = F[~F.excluded].copy()

print("\n" + "="*74); print("WITHIN-FILL REPEATABILITY (n = 2 reads)"); print("="*74)
pool = {}
for ch, (wl, src) in CH.items():
    v = R[R.src == src][f"rsd_{ch}"].dropna(); v = v[np.isfinite(v)]
    if len(v) < 3: continue
    rms = float(np.sqrt(np.mean(v**2))); pool[wl] = rms
    print(f"  {wl:>3d} nm  pooled RSD {rms:7.4f} %  "
          f"sigma_A {0.4343*rms/100:.2e} AU  (n = {len(v)})")

# ---------------------------------------------------- calibration
print("\n" + "="*74); print("CALIBRATION  (OLS and WLS, 95 % CI, n-2 dof)"); print("="*74)
cal = []
for juice, g in W.groupby("juice"):
    for wl in (405, 450, 515, 600, 690):
        if f"A{wl}" not in g: continue
        sub = g.dropna(subset=[f"A{wl}"])
        sub = sub[~sub[f"sat{wl}"].astype(bool) & np.isfinite(sub[f"A{wl}"])]
        if len(sub) < 4: continue
        x, y, n = sub.c.values, sub[f"A{wl}"].values, len(sub)
        b1, b0 = np.polyfit(x, y, 1)
        res = y - (b0 + b1*x); RSS = float(np.sum(res**2))
        syx = math.sqrt(RSS/(n-2)); Sxx = float(np.sum((x-x.mean())**2))
        sb1 = syx/math.sqrt(Sxx); t = stats.t.ppf(0.975, n-2)
        R2 = 1 - RSS/float(np.sum((y-y.mean())**2))
        p2 = np.polyfit(x, y, 2); RSS2 = float(np.sum((y-np.polyval(p2,x))**2))
        Fs = ((RSS-RSS2))/(RSS2/(n-3)) if n > 3 and RSS2 > 0 else np.nan
        pc = 1-stats.f.cdf(Fs,1,n-3) if np.isfinite(Fs) else np.nan
        sig = (sub[f"rsd{wl}"].values/100)*0.4343
        m = np.isfinite(sig) & (sig > 0)
        if m.sum() >= 4:
            w = 1/sig[m]**2; xw, yw = x[m], y[m]; Sw = w.sum()
            xm = (w*xw).sum()/Sw; ym = (w*yw).sum()/Sw
            Sxxw = (w*(xw-xm)**2).sum()
            b1w = (w*(xw-xm)*(yw-ym)).sum()/Sxxw
            chi2 = (w*(yw-(ym+b1w*(xw-xm)))**2).sum()/(len(xw)-2)
            sb1w = math.sqrt(chi2/Sxxw)
        else: b1w = sb1w = np.nan
        sB = pool.get(wl, np.nan)/100*0.4343
        cal.append(dict(juice=juice, wl=wl, n=n, b1=b1, ci1=t*sb1, b0=b0,
                        R2=R2, syx=syx, pcurv=pc, b1w=b1w, ci1w=t*sb1w,
                        LOD=3*sB/abs(b1)*100, LOQ=10*sB/abs(b1)*100,
                        dcmin=3*syx/abs(b1)*100))
C = pd.DataFrame(cal)
for juice, g in C.groupby("juice"):
    print(f"\n{juice.upper()}")
    print(f"  {'nm':>4s} {'n':>3s} {'b1':>8s} {'+/-':>7s} {'R2':>8s} "
          f"{'s_y|x':>7s} {'p(cur)':>7s} {'LOD%':>7s} {'LOQ%':>7s} "
          f"{'dc%':>7s} {'b1 WLS':>8s}")
    for _, r in g.sort_values("wl").iterrows():
        print(f"  {int(r.wl):>4d} {int(r.n):>3d} {r.b1:8.4f} {r.ci1:7.4f} "
              f"{r.R2:8.5f} {r.syx:7.4f} {r.pcurv:7.4f} {r.LOD:7.3f} "
              f"{r.LOQ:7.3f} {r.dcmin:7.2f} "
              f"{r.b1w:8.4f}" if np.isfinite(r.b1w) else
              f"  {int(r.wl):>4d} {int(r.n):>3d} {r.b1:8.4f} {r.ci1:7.4f} "
              f"{r.R2:8.5f} {r.syx:7.4f} {r.pcurv:7.4f} {r.LOD:7.3f} "
              f"{r.LOQ:7.3f} {r.dcmin:7.2f}       --")
    best = g.loc[g.dcmin.idxmin()]
    print(f"  -> best {int(best.wl)} nm: dc_min {best.dcmin:.2f} %, "
          f"R2 {best.R2:.5f}")

for juice, g in W.groupby("juice"):
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    for wl, mk in zip((450, 515, 600, 690), "osd^"):
        if f"A{wl}" not in g: continue
        s = g.dropna(subset=[f"A{wl}"]); s = s[~s[f"sat{wl}"].astype(bool)]
        if len(s) < 2: continue
        ax[0].plot(s.c*100, s[f"A{wl}"], mk+"-", ms=4, lw=1, label=f"{wl} nm")
        row = C[(C.juice == juice) & (C.wl == wl)]
        if len(row):
            r = row.iloc[0]
            ax[1].plot(s.c*100, s[f"A{wl}"]-(r.b0+r.b1*s.c), mk, ms=4)
    ax[1].axhline(0, color="k", lw=.8)
    ax[0].set(xlabel="concentration (% v/v)", ylabel="absorbance",
              title=f"{juice}: calibration")
    ax[1].set(xlabel="concentration (% v/v)", ylabel="residual (AU)",
              title="residuals")
    ax[0].legend(fontsize=7); ax[0].grid(alpha=.3); ax[1].grid(alpha=.3)
    fig.tight_layout(); fig.savefig(f"{OUT}/cal_{juice}.svg"); plt.close(fig)

# ------------------------------------------------- classification
print("\n" + "="*74); print("CLASSIFICATION"); print("="*74)
W["r1"] = W.A450/W.A690; W["r2"] = W.A515/W.A690; W["r3"] = W.A405/W.A690
good = W[(W.A690 >= 0.10) & (W.A690 <= 3.0) & np.isfinite(W.r1)
         & np.isfinite(W.r2) & ~W.sat450.astype(bool)
         & ~W.sat690.astype(bool)].copy()
print(f"usable fills: {len(good)} of {len(W)}")
for j, g in good.groupby("juice"):
    print(f"  {j:<14s} n={len(g)}  c = {g.c.min()*100:.0f}-{g.c.max()*100:.0f} %")
for r, nm in (("r1","A450/A690"), ("r2","A515/A690"), ("r3","A405/A690")):
    sub = good[np.isfinite(good[r])]
    st = {}
    print(f"\n{nm}")
    for j, g in sub.groupby("juice"):
        if len(g) < 2: continue
        st[j] = (g[r].mean(), g[r].std(ddof=1), len(g))
        print(f"  {j:<14s} R = {st[j][0]:8.4f} +/- {st[j][1]:.4f} (n={len(g)})")
    for a, b in itertools.combinations(st, 2):
        m1,s1,_ = st[a]; m2,s2,_ = st[b]; den = math.hypot(s1,s2)
        ns = abs(m1-m2)/den if den else float("inf")
        print(f"    {a:>13s} vs {b:<13s} n_sigma = {ns:7.2f}  "
              f"{'RESOLVED' if ns>=3 else '** NOT RESOLVED **'}")

# scatter feature from the now-unsaturated TSL
good["S"] = good.tsl/ (good.A690.replace(0, np.nan))
print("\nTSL scatter index S = tsl_full / A(690)")
st = {}
for j, g in good.groupby("juice"):
    if len(g) < 2: continue
    st[j] = (g.S.mean(), g.S.std(ddof=1), len(g))
    print(f"  {j:<14s} S = {st[j][0]:10.1f} +/- {st[j][1]:9.1f} (n={len(g)})")
for a, b in itertools.combinations(st, 2):
    m1,s1,_ = st[a]; m2,s2,_ = st[b]; den = math.hypot(s1,s2)
    ns = abs(m1-m2)/den if den else float("inf")
    print(f"    {a:>13s} vs {b:<13s} n_sigma = {ns:7.2f}  "
          f"{'RESOLVED' if ns>=3 else '** NOT RESOLVED **'}")

for feats, nm, fn in ((["r1","r2"], "[A450/A690, A515/A690]", "features_ratio"),
                      (["r1","S"],  "[A450/A690, S]",          "features_scatter")):
    sub = good.dropna(subset=feats)
    X = sub[feats].values; ys = sub.juice.values
    if len(X) < 4: continue
    Xs = (X - X.mean(0))/X.std(0)
    ok = 0
    for i in range(len(Xs)):
        tr = [(ys[k], Xs[k]) for k in range(len(Xs)) if k != i]
        cen = {j: np.mean([v for yy,v in tr if yy == j], 0) for j in set(ys)}
        ok += min(cen, key=lambda j: np.linalg.norm(Xs[i]-cen[j])) == ys[i]
    print(f"\nLOO nearest centroid on {nm}: {ok}/{len(Xs)} "
          f"({100*ok/len(Xs):.0f} %)")
    fig, ax = plt.subplots(figsize=(4.8, 4))
    for j, g in sub.groupby("juice"):
        ax.scatter(g[feats[0]], g[feats[1]], s=30, label=f"{j} (n={len(g)})")
    ax.set(xlabel=feats[0], ylabel=feats[1], title=nm)
    ax.legend(fontsize=7); ax.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(f"{OUT}/{fn}.svg"); plt.close(fig)

F.to_csv(f"{OUT}/per_fill.csv", index=False)
C.to_csv(f"{OUT}/calibration_fits.csv", index=False)
print(f"\nSVG figures and tables in {OUT}/")
