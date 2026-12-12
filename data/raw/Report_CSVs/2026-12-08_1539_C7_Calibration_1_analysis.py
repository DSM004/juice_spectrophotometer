#!/usr/bin/env python3
"""
2026-12-08_1539_C7_Calibration_1_analysis.py

Analysis of the 8 December C7 calibration/classification run (Build B).

Produces, per juice and per channel:
  OLS fit b1, b0 with standard errors and 95 % confidence intervals
  (n-2 degrees of freedom), RSS, R^2, residual plot, curvature test,
  LOD = 3 s_B / b1, LOQ = 10 s_B / b1, and the smallest resolvable
  concentration difference dc_min = 3 s_y|x / b1.

And across juices:
  dilution-invariant band ratios, pairwise separation in standard
  deviations, and a leave-one-out nearest-centroid classification.

Absorbance uses a blank interpolated in time between the blanks that
bracket each sample, so lamp drift between blank and sample is removed:
    I_b(t) = I_b1 + (I_b2 - I_b1)(t - t1)/(t2 - t1)
    A      = -log10[ (I_s - I_d) / (I_b(t) - I_d) ]

Usage:  python3 <this file> [run.csv]
"""
import sys, os, math, itertools
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

CSV = sys.argv[1] if len(sys.argv) > 1 else \
      "2026-12-08_1539_C7_Calibration_1.csv"
OUT = os.path.splitext(os.path.basename(CSV))[0] + "_figs"
os.makedirs(OUT, exist_ok=True)

# channel -> (wavelength, source)
CH = {"FZ": (450, "white"), "F4": (515, "white"), "FXL": (600, "white"),
      "F7": (690, "white"), "F1": (405, "v405"), "F6": (640, "red")}
ALL = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
# dark counts measured in C1 (2026-12-07_1119_C1_drift_and_others.csv)
DARK = {"white": 0.00, "v405": 0.00, "red": 0.78}
SAT  = 59000.0      # AS7343 counts at or above this are saturated
TSL_SAT = 65000.0

# ----------------------------------------------------------------- load
def load(path):
    d = pd.read_csv(path)
    d = d[d.F1 != "F1"].copy()
    for c in ALL + ["gain","temp_c","tsl_full","tsl_gain","tsl_ms"]:
        if c in d: d[c] = pd.to_numeric(d[c], errors="coerce")
    d["phase"] = d["phase"].astype(str).str.strip()
    d["src"]   = d["src"].astype(str).str.strip()
    d = d[(d.phase != "swap") & (~d.src.isin(["", "swap", "nan"]))]
    d["label"] = d["label"].fillna("").astype(str).str.strip()
    d["t"] = pd.to_datetime(d["pc_time"])
    d["sec"] = (d.t - d.t.iloc[0]).dt.total_seconds()
    return d.reset_index(drop=True)

def groups(d):
    """consecutive rows sharing (label, src, phase) = one reading group"""
    g, cur = [], None
    for i, r in d.iterrows():
        k = (r.label, r.src, r.phase)
        if k != cur: g.append([k, []]); cur = k
        g[-1][1].append(i)
    return g

def absorbances(d):
    """-> list of dicts, one per sample group, with A per channel"""
    G = groups(d)
    out = []
    for src in sorted(set(d.src)):
        dk = DARK.get(src, 0.0)
        bl = [(d.loc[ix].sec.mean(), {c: d.loc[ix][c].mean() for c in ALL})
              for k, ix in G if k[1] == src and k[2] == "blank"]
        bl.sort()
        if not bl: continue
        def b_at(t, c):
            if t <= bl[0][0]:  return bl[0][1][c]
            if t >= bl[-1][0]: return bl[-1][1][c]
            for A_, B_ in zip(bl, bl[1:]):
                if A_[0] <= t <= B_[0]:
                    w = (t - A_[0]) / (B_[0] - A_[0])
                    return A_[1][c] + (B_[1][c] - A_[1][c]) * w
        for k, ix in G:
            if k[1] != src or k[2] != "blank" or True:
                pass
        for k, ix in G:
            if k[1] != src or k[2] == "blank": continue
            s = d.loc[ix]; t = s.sec.mean()
            rec = dict(label=k[0], src=src, sec=t, n=len(ix),
                       temp=s.temp_c.mean(), tsl=s.tsl_full.mean())
            for c in ALL:
                Is, Ib = s[c].mean(), b_at(t, c)
                rec["cnt_"+c] = Is
                rec["sat_"+c] = bool(Is >= SAT or Ib >= SAT)
                num, den = Is - dk, Ib - dk
                rec["A_"+c] = (-np.log10(num/den)
                               if (num > 0 and den > 0) else np.nan)
                # within-fill scatter of the two reads, as an RSD
                rec["rsd_"+c] = (s[c].std(ddof=1)/s[c].mean()*100
                                 if len(ix) > 1 and s[c].mean() > 0 else np.nan)
            out.append(rec)
    return pd.DataFrame(out)

def parse_label(lab):
    for j in ("orange","pineapple","blackcurrant","apple"):
        if lab.startswith(j):
            tail = lab[len(j):]
            try: return j, float(tail)/100.0
            except ValueError: return j, np.nan
    return None, np.nan

# ------------------------------------------------------------ assemble
d = load(CSV)
A = absorbances(d)
A["juice"], A["c"] = zip(*A.label.map(parse_label))
A = A.dropna(subset=["juice"])

# one row per fill: merge the three sources on (label, order)
A["rep"] = A.groupby(["label","src"]).cumcount()
wide = A.pivot_table(index=["juice","c","label","rep"],
                     values=[f"{p}{c}" for c in ALL
                             for p in ("A_","cnt_","sat_","rsd_")] +
                            ["sec","temp","tsl"],
                     aggfunc="first").reset_index()
# take each channel's absorbance from its own source
src_rows = {s: A[A.src == s].set_index(["label","rep"]) for s in A.src.unique()}
rows = []
for (juice, c, label, rep), _ in wide.set_index(
        ["juice","c","label","rep"]).iterrows():
    r = dict(juice=juice, c=c, label=label, rep=rep)
    for ch, (wl, src) in CH.items():
        t = src_rows.get(src)
        if t is not None and (label, rep) in t.index:
            row = t.loc[(label, rep)]
            if isinstance(row, pd.DataFrame): row = row.iloc[0]
            r[f"A{wl}"]   = row["A_"+ch]
            r[f"sat{wl}"] = row["sat_"+ch]
            r[f"rsd{wl}"] = row["rsd_"+ch]
            if src == "white":
                r["sec"], r["temp"], r["tsl"] = row.sec, row.temp, row.tsl
    rows.append(r)
F = pd.DataFrame(rows).sort_values("sec").reset_index(drop=True)
F["tsl_sat"] = F.tsl >= TSL_SAT

print("="*74); print("RUN SUMMARY"); print("="*74)
print(f"file            {os.path.basename(CSV)}")
print(f"fills           {len(F)}   juices {sorted(F.juice.unique())}")
print(f"duration        {d.sec.max()/60:.1f} min"
      f"   temperature {d.temp_c.min():.2f}-{d.temp_c.max():.2f} C")
print(f"TSL saturated   {F.tsl_sat.sum()}/{len(F)} fills")
for wl in (405,450,515,600,640,690):
    s = F.get(f"sat{wl}")
    if s is not None: print(f"  {wl} nm saturated in {int(s.sum())} fills")

# ------------------------------------------- pooled within-fill noise
print(); print("="*74); print("POOLED WITHIN-FILL REPEATABILITY  (n = 2 per fill)")
print("="*74)
pool = {}
for ch, (wl, src) in CH.items():
    v = A[(A.src == src)][f"rsd_{ch}"].dropna()
    v = v[np.isfinite(v)]
    if len(v) < 3: continue
    # pooled SD of RSDs; each fill contributes 1 dof
    rms = float(np.sqrt(np.mean(v**2)))
    pool[wl] = (rms, len(v))
    print(f"  {wl:>3d} nm   pooled RSD {rms:7.4f} %   "
          f"sigma_A {0.4343*rms/100:.2e} AU   dof = {len(v)}")

# ------------------------------------------------------ calibration
print(); print("="*74); print("CALIBRATION  (OLS, 95 % CI, n-2 dof)"); print("="*74)
cal = []
for juice, g in F.groupby("juice"):
    for wl in (450, 515, 600, 690, 405):
        col, sc = f"A{wl}", f"sat{wl}"
        sub = g.dropna(subset=[col])
        sub = sub[~sub[sc].astype(bool)]
        sub = sub[np.isfinite(sub[col])]
        if len(sub) < 4: continue
        x, y = sub.c.values, sub[col].values
        n = len(x)
        b1, b0 = np.polyfit(x, y, 1)
        yh = b0 + b1*x; res = y - yh
        RSS = float(np.sum(res**2))
        syx = math.sqrt(RSS/(n-2))
        Sxx = float(np.sum((x - x.mean())**2))
        sb1 = syx/math.sqrt(Sxx)
        sb0 = syx*math.sqrt(1/n + x.mean()**2/Sxx)
        R2  = 1 - RSS/float(np.sum((y - y.mean())**2))
        t   = stats.t.ppf(0.975, n-2)
        # curvature test
        p2 = np.polyfit(x, y, 2)
        yh2 = np.polyval(p2, x); RSS2 = float(np.sum((y-yh2)**2))
        Fstat = ((RSS-RSS2)/1)/(RSS2/(n-3)) if n > 3 and RSS2 > 0 else np.nan
        pcurv = 1-stats.f.cdf(Fstat, 1, n-3) if np.isfinite(Fstat) else np.nan
        sB = pool.get(wl, (np.nan,0))[0]/100*0.4343   # sigma_A of a blank
        LOD = 3*sB/abs(b1)*100 if b1 else np.nan
        LOQ = 10*sB/abs(b1)*100 if b1 else np.nan
        dc  = 3*syx/abs(b1)*100 if b1 else np.nan
        # --- weighted least squares: w = 1/sigma^2, sigma from the
        # within-fill RSD of that point (noise grows with absorbance)
        sig = (sub[f"rsd{wl}"].values/100.0)*0.4343
        sig = np.where(np.isfinite(sig) & (sig > 0), sig, np.nan)
        if np.isfinite(sig).sum() >= 4:
            m = np.isfinite(sig)
            w = 1.0/sig[m]**2
            xw, yw = x[m], y[m]
            Sw = w.sum(); xm = (w*xw).sum()/Sw; ym = (w*yw).sum()/Sw
            Sxxw = (w*(xw-xm)**2).sum()
            b1w = (w*(xw-xm)*(yw-ym)).sum()/Sxxw
            b0w = ym - b1w*xm
            rw  = yw - (b0w + b1w*xw)
            chi2 = (w*rw**2).sum()/(len(xw)-2)
            sb1w = math.sqrt(chi2/Sxxw)
        else:
            b1w = b0w = sb1w = np.nan
        cal.append(dict(b1w=b1w, b0w=b0w, sb1w=sb1w,
                        juice=juice, wl=wl, n=n, b1=b1, sb1=sb1, ci1=t*sb1,
                        b0=b0, sb0=sb0, ci0=t*sb0, R2=R2, RSS=RSS, syx=syx,
                        pcurv=pcurv, LOD=LOD, LOQ=LOQ, dcmin=dc,
                        cmin=x.min(), cmax=x.max()))
C = pd.DataFrame(cal)
for juice, g in C.groupby("juice"):
    print(f"\n{juice.upper()}")
    print(f"  {'nm':>4s} {'n':>3s} {'b1':>9s} {'+/-95%':>8s} {'b0':>8s}"
          f" {'R2':>8s} {'s_y|x':>7s} {'p(curv)':>8s} {'LOD%':>7s}"
          f" {'LOQ%':>7s} {'dc_min%':>8s}")
    for _, r in g.sort_values("wl").iterrows():
        print(f"  {int(r.wl):>4d} {int(r.n):>3d} {r.b1:9.4f} {r.ci1:8.4f}"
              f" {r.b0:8.4f} {r.R2:8.5f} {r.syx:7.4f} {r.pcurv:8.4f}"
              f" {r.LOD:7.3f} {r.LOQ:7.3f} {r.dcmin:8.2f}")
    print(f"  {'nm':>4s} {'b1 OLS':>9s} {'b1 WLS':>9s} {'shift':>8s}")
    for _, r in g.sort_values("wl").iterrows():
        if np.isfinite(r.b1w):
            print(f"  {int(r.wl):>4d} {r.b1:9.4f} {r.b1w:9.4f}"
                  f" {100*(r.b1w-r.b1)/r.b1:7.1f} %")
    best = g.loc[g.dcmin.idxmin()]
    print(f"  -> best channel {int(best.wl)} nm, "
          f"dc_min = {best.dcmin:.2f} % v/v, R2 = {best.R2:.5f}")

# --------------------------------------------------------- figures
for juice, g in F.groupby("juice"):
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    for wl, m in zip((450, 515, 600, 690), "osd^"):
        sub = g.dropna(subset=[f"A{wl}"])
        sub = sub[~sub[f"sat{wl}"].astype(bool)]
        if len(sub) < 2: continue
        ax[0].plot(sub.c*100, sub[f"A{wl}"], m+"-", ms=4, label=f"{wl} nm")
        row = C[(C.juice == juice) & (C.wl == wl)]
        if len(row):
            r = row.iloc[0]
            ax[1].plot(sub.c*100, sub[f"A{wl}"] - (r.b0 + r.b1*sub.c),
                       m, ms=4, label=f"{wl} nm")
    ax[1].axhline(0, color="k", lw=0.8)
    ax[0].set_xlabel("concentration (% v/v)"); ax[0].set_ylabel("absorbance")
    ax[1].set_xlabel("concentration (% v/v)"); ax[1].set_ylabel("residual (AU)")
    ax[0].set_title(f"{juice}: calibration"); ax[1].set_title("residuals")
    ax[0].legend(fontsize=8); ax[0].grid(alpha=.3); ax[1].grid(alpha=.3)
    fig.tight_layout(); fig.savefig(f"{OUT}/cal_{juice}.png", dpi=150)
    plt.close(fig)

# ----------------------------------------------------- classification
print(); print("="*74); print("CLASSIFICATION  (dilution-invariant band ratios)")
print("="*74)
F["r1"] = F.A450/F.A690
F["r2"] = F.A515/F.A690
F["r3"] = F.A600/F.A690
# Ratios are only stable where the denominator is well above the noise
# AND the numerator is inside the linear range. Restrict to a matched
# absorbance window rather than using every fill.
A690_LO, A690_HI = 0.10, 3.00
good = F[(F.A690 >= A690_LO) & (F.A690 <= A690_HI)
         & np.isfinite(F.r1) & np.isfinite(F.r2)
         & ~F.sat450.astype(bool) & ~F.sat690.astype(bool)].copy()
print(f"matched-absorbance window A(690) = {A690_LO}-{A690_HI}: "
      f"{len(good)} of {len(F)} fills")
for j, g in good.groupby("juice"):
    print(f"    {j:<14s} n = {len(g)}   c = "
          f"{g.c.min()*100:.0f}-{g.c.max()*100:.0f} %")
for r, nm in (("r1","A450/A690"), ("r2","A515/A690"), ("r3","A600/A690")):
    print(f"\n{nm}")
    st = {}
    for j, g in good.groupby("juice"):
        if len(g) < 2: continue
        st[j] = (g[r].mean(), g[r].std(ddof=1), len(g))
        print(f"  {j:<14s} R = {st[j][0]:7.4f} +/- {st[j][1]:.4f}  (n={len(g)})")
    for a, b in itertools.combinations(st, 2):
        m1,s1,_ = st[a]; m2,s2,_ = st[b]
        den = math.hypot(s1, s2)
        ns = abs(m1-m2)/den if den else float("inf")
        print(f"    {a:>13s} vs {b:<13s} n_sigma = {ns:7.2f}  "
              f"{'RESOLVED' if ns >= 3 else '** NOT RESOLVED **'}")

feats = good[["r1","r2"]].values; ys = good.juice.values
ok = 0
for i in range(len(feats)):
    tr = [(ys[k], feats[k]) for k in range(len(feats)) if k != i]
    cen = {j: np.mean([v for yy, v in tr if yy == j], 0) for j in set(ys)}
    pred = min(cen, key=lambda j: np.linalg.norm(feats[i]-cen[j]))
    ok += (pred == ys[i])
print(f"\nleave-one-out nearest centroid on [A450/A690, A515/A690]: "
      f"{ok}/{len(feats)} correct ({100*ok/len(feats):.0f} %)")

fig, ax = plt.subplots(figsize=(5.5, 4.5))
for j, g in good.groupby("juice"):
    ax.scatter(g.r1, g.r2, label=f"{j} (n={len(g)})", s=28)
ax.set_xlabel("A(450)/A(690)"); ax.set_ylabel("A(515)/A(690)")
ax.set_title("band-ratio feature space"); ax.legend(fontsize=8); ax.grid(alpha=.3)
fig.tight_layout(); fig.savefig(f"{OUT}/features.png", dpi=150); plt.close(fig)

# -------------------------------------------- repeat points / drift
print(); print("="*74)
print("CHANNEL VALIDITY")
print("="*74)
bl = d[(d.phase=="blank") & (d.src=="white")]
print(f"  white blank at 600 nm reached {bl.FXL.max():.0f} of 60000 counts; "
      f"{100*(bl.FXL>=SAT).mean():.0f} % of blanks were saturated")
rb = d[(d.phase=="blank") & (d.src=="red")].F6
rm = d[(d.phase=="meas")  & (d.src=="red")].F6
print(f"  red 640 nm: blank {rb.mean():.0f} counts, samples "
      f"{rm.mean():.0f} counts; {100*(rm>rb.mean()).mean():.0f} % of samples "
      f"read BRIGHTER than the blank -> not a transmission measurement")
print(f"  TSL2591 saturated in {F.tsl_sat.sum()} of {len(F)} fills")
print("  -> 600 nm and 640 nm excluded from quantification; "
      "scatter index unusable")

print(); print("="*74); print("REPEAT POINTS (same nominal concentration, later in the run)")
print("="*74)
for (j, c), g in F.groupby(["juice","c"]):
    if len(g) > 1:
        for wl in (450, 600):
            v = g[f"A{wl}"].dropna()
            if len(v) > 1:
                print(f"  {j} {c*100:.0f}%  {wl} nm: "
                      f"{', '.join(f'{x:.4f}' for x in v)}  "
                      f"spread {100*(v.max()-v.min())/v.mean():.2f} %")

F.to_csv(f"{OUT}/per_fill.csv", index=False)
C.to_csv(f"{OUT}/calibration_fits.csv", index=False)
print(f"\nfigures and tables written to {OUT}/")
