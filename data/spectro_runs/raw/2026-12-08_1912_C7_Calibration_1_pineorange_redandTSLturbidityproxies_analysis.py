#!/usr/bin/env python3
"""
2026-12-08_1912_C7_Calibration_1_pineorange_redandTSLturbidityproxies_analysis.py

Orange and pineapple at 100, 70, 50 and 30 % v/v, with the third-bore
(640 nm) source dropped to 256x so that its previously saturating channel
can be used as a 0-degree turbidity proxy, alongside the TSL2591 at 428x
as the 90-degree proxy. One blackcurrant fill is included as a reference.

Figures are written as SVG for Inkscape.
Usage: python3 <this file> [run.csv]
"""
import sys, os, math, re, itertools
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

CSV = sys.argv[1] if len(sys.argv) > 1 else \
  "2026-12-08_1912_C7_Calibration_1_pineorange_redandTSLturbidityproxies.csv"
BASE = os.path.splitext(os.path.basename(CSV))[0]
OUT  = BASE + "_figs"; os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"svg.fonttype": "none", "font.size": 9})

ALL = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
CH  = {"FZ":(450,"white"), "F4":(515,"white"), "FXL":(600,"white"),
       "F7":(690,"white"), "F1":(405,"v405"),  "F6":(640,"red")}
JUICE = {"o":"orange", "p":"pineapple", "b":"blackcurrant"}
SAT, TSL_SAT = 59000.0, 65000.0

def parse(lab):
    L = str(lab).strip().lower()
    if L in ("b","blank"): return "blank", None, np.nan
    m = re.fullmatch(r"([opb])\s*(\d{1,3})", L)
    if m: return "sample", JUICE[m.group(1)], int(m.group(2))/100.0
    return "other", None, np.nan

d = pd.read_csv(CSV); d = d[d.F1 != "F1"].copy()
for c in ALL + ["gain","temp_c","tsl_full"]:
    d[c] = pd.to_numeric(d[c], errors="coerce")
d["phase"] = d.phase.astype(str).str.strip()
d["src"]   = d.src.astype(str).str.strip()
d["t"] = pd.to_datetime(d.pc_time); d["sec"] = (d.t-d.t.iloc[0]).dt.total_seconds()
d[["kind","juice","c"]] = [parse(l) for l in d.label]

dark = {}
for s, tag in (("white","dark_white"),("v405","dark_v405"),("red","dark_red")):
    g = d[d.src == tag]
    dark[s] = {c: (g[c].mean() if len(g) else 0.0) for c in ALL}
    dark[s]["tsl"] = g.tsl_full.mean() if len(g) else 0.0

lit = d[d.phase == "lit"].copy()
def groups(x):
    g, cur = [], None
    for i, r in x.iterrows():
        k = (str(r.label).strip(), r.src)
        if k != cur: g.append([k, []]); cur = k
        g[-1][1].append(i)
    return g

# drop within-group outlier reads (cuvette-insertion transients)
def clean(s, col):
    """Drop cuvette-insertion transients. With only two reads a median test
    cannot work, so: if the two differ by more than 20 %, keep the LATER one,
    the first being taken while the cuvette was still settling."""
    v = s[col].values
    if len(v) < 2: return s
    if v.min() > 0 and (v.max()-v.min())/v.min() > 0.20:
        return s.iloc[[-1]]
    return s

rows, dropped = [], 0
for src in ("white","v405","red"):
    sub = lit[lit.src == src]; G = groups(sub)
    bl = sorted((sub.loc[ix].sec.mean(),
                 {c: sub.loc[ix][c].mean() for c in ALL+["tsl_full"]})
                for k, ix in G if parse(k[0])[0] == "blank")
    if not bl: continue
    def b_at(t, c):
        if t <= bl[0][0]:  return bl[0][1][c]
        if t >= bl[-1][0]: return bl[-1][1][c]
        for A_, B_ in zip(bl, bl[1:]):
            if A_[0] <= t <= B_[0]:
                w = (t-A_[0])/(B_[0]-A_[0])
                return A_[1][c] + (B_[1][c]-A_[1][c])*w
    for k, ix in G:
        kind, juice, c = parse(k[0])
        if kind != "sample": continue
        s0 = lit.loc[ix]; s = clean(s0, "FXL" if src=="white" else
                                        ("F1" if src=="v405" else "F6"))
        dropped += len(s0) - len(s)
        t = s.sec.mean()
        r = dict(juice=juice, c=c, src=src, sec=t, n=len(s),
                 temp=s.temp_c.mean())
        for ch in ALL:
            Is, Ib, dk = s[ch].mean(), b_at(t, ch), dark[src][ch]
            r["A_"+ch]   = -np.log10((Is-dk)/(Ib-dk)) if (Is-dk)>0 and (Ib-dk)>0 else np.nan
            r["T_"+ch]   = (Is-dk)/(Ib-dk) if (Ib-dk)>0 else np.nan
            r["sat_"+ch] = bool(Is >= SAT or Ib >= SAT)
        Ts, Tb, Td = s.tsl_full.mean(), b_at(t,"tsl_full"), dark[src]["tsl"]
        r["tsl"] = Ts; r["tsl_sat"] = bool(Ts >= TSL_SAT)
        r["T_tsl"] = (Ts-Td)/(Tb-Td) if (Tb-Td) > 0 else np.nan
        rows.append(r)
R = pd.DataFrame(rows)
print(f"dropped {dropped} outlier read(s) (cuvette-insertion transients)")

idx = {s: R[R.src==s].set_index(["juice","c"]) for s in R.src.unique()}
F = []
for (j,c), _ in R.groupby(["juice","c"]):
    r = dict(juice=j, c=c)
    for ch,(wl,src) in CH.items():
        T = idx.get(src)
        if T is not None and (j,c) in T.index:
            row = T.loc[(j,c)]
            if isinstance(row, pd.DataFrame): row = row.iloc[0]
            r[f"A{wl}"], r[f"sat{wl}"] = row["A_"+ch], row["sat_"+ch]
            if src == "red":
                r["T640"] = row["T_F6"]; r["Ttsl"] = row["T_tsl"]
                r["tsl"] = row["tsl"];   r["tsl_sat"] = row["tsl_sat"]
    F.append(r)
F = pd.DataFrame(F).sort_values(["juice","c"]).reset_index(drop=True)

print("\n"+"="*78); print("TURBIDITY PROXIES, 0 deg (640 nm, red at 256x) and 90 deg (TSL at 428x)")
print("="*78)
print(f"{'juice':<13s}{'c':>5s}{'T(640)':>9s}{'sat':>5s}{'TSL':>9s}{'T(TSL)':>9s}{'sat':>5s}")
for _, r in F.sort_values(["c","juice"], ascending=[False,True]).iterrows():
    print(f"{r.juice:<13s}{r.c:5.2f}{r.T640:9.3f}{'Y' if r.sat640 else '-':>5s}"
          f"{r.tsl:9.0f}{r.Ttsl:9.1f}{'Y' if r.tsl_sat else '-':>5s}")

print("\nMATCHED-CONCENTRATION RATIO, pineapple / orange")
print(f"  {'c':>5s}{'T640 p/o':>11s}{'TSL p/o':>11s}")
for c in sorted(set(F.c), reverse=True):
    o = F[(F.juice=="orange")&(F.c==c)]; p = F[(F.juice=="pineapple")&(F.c==c)]
    if len(o) and len(p):
        print(f"  {c:5.2f}{p.T640.iloc[0]/o.T640.iloc[0]:11.2f}"
              f"{p.tsl.iloc[0]/o.tsl.iloc[0]:11.2f}")

# ------------------------------------------------- separation
print("\n"+"="*78); print("SEPARATION, orange vs pineapple (n = 4 each)"); print("="*78)
F["logT640"] = np.log10(F.T640)
# combined proxy: the two channels respond in opposite directions, so their
# log ratio is the natural single discriminator
F["Q"] = np.log10(F.T640*1e4/F.tsl)
F["r1"] = F.A450/F.A690; F["r2"] = F.A515/F.A690
feats = [("r1","A450/A690",False), ("r2","A515/A690",False),
         ("logT640","log10 T(640), 0 deg",False),
         ("Ttsl","T(TSL), 90 deg",True),
         ("Q","Q = log10(T640 x 1e4 / TSL)",False)]
sep = []
for col, nm, usesat in feats:
    sub = F[F.juice.isin(["orange","pineapple"])].dropna(subset=[col])
    if usesat: sub = sub[~sub.tsl_sat.astype(bool)]
    st = {}
    for j, g in sub.groupby("juice"):
        if len(g) < 2: continue
        st[j] = (g[col].mean(), g[col].std(ddof=1), len(g))
    if len(st) < 2:
        print(f"{nm:<24s} insufficient unsaturated data "
              f"({ {k:v[2] for k,v in st.items()} })"); continue
    (m1,s1,n1),(m2,s2,n2) = st["orange"], st["pineapple"]
    ns = abs(m1-m2)/math.hypot(s1,s2)
    tt = stats.ttest_ind(sub[sub.juice=="orange"][col],
                         sub[sub.juice=="pineapple"][col], equal_var=False)
    print(f"{nm:<24s} orange {m1:9.3f}+/-{s1:7.3f} (n={n1})   "
          f"pineapple {m2:9.3f}+/-{s2:7.3f} (n={n2})")
    print(f"{'':24s} n_sigma = {ns:6.2f}   Welch p = {tt.pvalue:.4f}   "
          f"{'RESOLVED' if ns>=3 else '** NOT RESOLVED **'}")
    sep.append(dict(feature=nm, o_mean=m1, o_sd=s1, p_mean=m2, p_sd=s2,
                    nsigma=ns, pval=tt.pvalue))

# ---------------------------- paired comparison at matched concentration
print("\n"+"="*78)
print("PAIRED COMPARISON AT MATCHED CONCENTRATION  (pineapple vs orange)")
print("="*78)
print(f"  {'c':>5s}{'T640 p/o':>11s}{'TSL p/o':>10s}{'dQ':>9s}")
dq = []
for c in sorted(set(F.c), reverse=True):
    o = F[(F.juice=="orange")&(F.c==c)]; p = F[(F.juice=="pineapple")&(F.c==c)]
    if len(o) and len(p):
        dq.append(p.Q.iloc[0]-o.Q.iloc[0])
        print(f"  {c:5.2f}{p.T640.iloc[0]/o.T640.iloc[0]:11.2f}"
              f"{p.tsl.iloc[0]/o.tsl.iloc[0]:10.2f}{dq[-1]:+9.3f}")
if len(dq) >= 3:
    tt = stats.ttest_1samp(dq, 0)
    print(f"  mean dQ = {np.mean(dq):+.3f} +/- {np.std(dq,ddof=1):.3f}  "
          f"(n={len(dq)}, all same sign: {len(set(np.sign(dq)))==1})")
    print(f"  paired t vs 0: t = {tt.statistic:.2f}, p = {tt.pvalue:.4f}   "
          f"{'SIGNIFICANT' if tt.pvalue < 0.05 else 'not significant'}")

# ------------------------------------------------- quantification
print("\n"+"="*78); print("QUANTIFICATION (n = 4 points per juice)"); print("="*78)
cal = []
for juice, g in F[F.juice.isin(["orange","pineapple"])].groupby("juice"):
    for col, nm in (("A450","A(450)"), ("A405","A(405)"), ("A690","A(690)"),
                    ("logT640","log10 T(640)"), ("Ttsl","T(TSL) 90 deg")):
        sub = g.dropna(subset=[col])
        if col == "Ttsl": sub = sub[~sub.tsl_sat.astype(bool)]
        if col in ("A450","A405","A690"):
            wl = int(col[1:]); sub = sub[~sub[f"sat{wl}"].astype(bool)]
        sub = sub[np.isfinite(sub[col])]
        if len(sub) < 3: continue
        x, y, n = sub.c.values, sub[col].values, len(sub)
        b1, b0 = np.polyfit(x, y, 1); res = y-(b0+b1*x)
        RSS = float(np.sum(res**2)); syx = math.sqrt(RSS/(n-2))
        Sxx = float(np.sum((x-x.mean())**2)); sb1 = syx/math.sqrt(Sxx)
        R2 = 1-RSS/float(np.sum((y-y.mean())**2))
        t = stats.t.ppf(0.975, n-2)
        cal.append(dict(juice=juice, feature=nm, n=n, b1=b1, ci=t*sb1,
                        R2=R2, dcmin=3*syx/abs(b1)*100))
C = pd.DataFrame(cal)
for juice, g in C.groupby("juice"):
    print(f"\n{juice.upper()}")
    print(f"  {'feature':<16s}{'n':>3s}{'b1':>10s}{'+/-95%':>9s}{'R2':>9s}{'dc_min%':>9s}")
    for _, r in g.iterrows():
        print(f"  {r.feature:<16s}{int(r.n):>3d}{r.b1:10.3f}{r.ci:9.3f}"
              f"{r.R2:9.5f}{r.dcmin:9.1f}")

# ------------------------------------------------- figures
fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
for j, g in F[F.juice.isin(["orange","pineapple"])].groupby("juice"):
    g = g.sort_values("c")
    ax[0].plot(g.c*100, g.T640, "o-", ms=5, label=j)
    gs = g[~g.tsl_sat.astype(bool)]
    ax[1].plot(g.c*100, g.tsl, "o--", ms=4, alpha=.35)
    ax[1].plot(gs.c*100, gs.tsl, "o-", ms=5, label=j)
ax[1].axhline(65535, color="r", ls=":", lw=1)
ax[1].text(35, 66500, "TSL full scale", color="r", fontsize=7)
ax[0].set(xlabel="concentration (% v/v)", ylabel="T(640), sample / blank",
          title="0$^\\circ$ proxy: 640 nm transmittance")
ax[1].set(xlabel="concentration (% v/v)", ylabel="TSL counts",
          title="90$^\\circ$ proxy: TSL2591")
for a in ax: a.grid(alpha=.3); a.legend(fontsize=8)
fig.tight_layout(); fig.savefig(f"{OUT}/{BASE}_turbidity.svg"); plt.close(fig)

fig, ax = plt.subplots(figsize=(4.8, 4))
for j, g in F[F.juice.isin(["orange","pineapple"])].groupby("juice"):
    ax.scatter(g.logT640, g.tsl, s=45, label=j)
    for _, r in g.iterrows():
        ax.annotate(f"{r.c*100:.0f}", (r.logT640, r.tsl), fontsize=7,
                    xytext=(4,3), textcoords="offset points")
ax.axhline(65535, color="r", ls=":", lw=1)
ax.plot([], [], " ", label="labels = % v/v")
ax.set(xlabel="$\\log_{10} T(640)$, 0$^\\circ$", ylabel="TSL counts, 90$^\\circ$",
       title="two turbidity proxies")
ax.legend(fontsize=8); ax.grid(alpha=.3)
fig.tight_layout(); fig.savefig(f"{OUT}/{BASE}_proxyspace.svg"); plt.close(fig)

F.to_csv(f"{OUT}/{BASE}_per_fill.csv", index=False)
pd.DataFrame(sep).to_csv(f"{OUT}/{BASE}_separation.csv", index=False)
C.to_csv(f"{OUT}/{BASE}_fits.csv", index=False)
print(f"\nwritten to {OUT}/")
