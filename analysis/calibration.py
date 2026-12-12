#!/usr/bin/env python3
"""
calibration.py  -  the SECOND model: concentration within a known juice.

  python3 calibration.py fit     [--table training_conc.csv] [--model model_conc.json]
  python3 calibration.py predict UNKNOWNS.csv --juice orange --all
  python3 calibration.py predict UNKNOWNS.csv --juice apple --label u3

Strictly separate from the juice-type model, and trained ONLY on pipetted
dilutions (rows with pipetted = yes).  Jug-made home dilutions are excluded by
the fitter itself, not by hand: a calibration is only as good as its x-axis.

MODEL.  Ordinary least squares of absorbance on juice fraction, one line per
juice per channel:

    A = b1*c + b0
    b1   = SUM (ci-cbar)(Ai-Abar) / SUM (ci-cbar)^2
    b0   = Abar - b1*cbar
    s_yx = sqrt( SUM (Ai - b1*ci - b0)^2 / (n-2) )

PREDICTION is the inverse, with the standard inverse-prediction uncertainty
(Miller & Miller):

    chat   = (A - b0)/b1
    s_chat = (s_yx/b1) * sqrt( 1/m + 1/n + (A - Abar)^2 / (b1^2 * Sxx) )

m is the number of repeat reads averaged for the unknown, n the number of
calibration points, Sxx = SUM (ci-cbar)^2.  The term in (A - Abar)^2 is why a
prediction near the middle of the calibration range is tighter than one at the
ends, and why extrapolating is reported as out of range.

CHANNEL CHOICE.  `fit` scores every channel per juice and picks the one with
the smallest LOD, but refuses a channel whose quadratic term is significant
(|b2|/s_b2 > 2.5) unless no linear channel exists.  For a curved juice it also
stores the largest c for which the linear model holds, and `predict` warns
when the answer falls outside it.
"""
import argparse, json, os, sys, math, fnmatch
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import rows

CHANS   = ["A450", "A515", "A600", "A690", "A405"]
U_LINEAR = 0.0186        # C4 combined handling uncertainty, AU: the residual
                         # budget inside which a line is "good enough"


def ols(c, y):
    n = len(c); b1, b0 = np.polyfit(c, y, 1); yh = b1 * c + b0
    rss = float(((y - yh) ** 2).sum()); tss = float(((y - y.mean()) ** 2).sum())
    s_yx = float(np.sqrt(rss / (n - 2)))
    Sxx  = float(((c - c.mean()) ** 2).sum())
    return dict(b1=float(b1), b0=float(b0), n=int(n), Sxx=Sxx, cbar=float(c.mean()),
                Abar=float(y.mean()), s_yx=s_yx, R2=float(1 - rss / tss) if tss else np.nan,
                s_b1=float(s_yx / np.sqrt(Sxx)), LOD=float(3 * s_yx / b1),
                LOQ=float(10 * s_yx / b1), cmin=float(c.min()), cmax=float(c.max()),
                resid=[float(v) for v in (y - yh)])


def curvature(c, y):
    n = len(c)
    if n < 5: return None
    X = np.vstack([c ** 2, c, np.ones(n)]).T
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b; s2 = float((r ** 2).sum() / (n - 3))
    sb2 = math.sqrt(float(s2 * np.linalg.inv(X.T @ X)[0, 0]))
    return dict(b2=float(b[0]), s_b2=sb2, t=float(abs(b[0]) / sb2) if sb2 else np.nan)


def fit(args):
    df = pd.read_csv(args.table)
    df = df[df["exclude"].fillna("").astype(str).str.strip() == ""]
    df = df[df["pipetted"].astype(str).str.lower() == "yes"]
    if df.empty:
        sys.exit("no pipetted rows: the concentration model may only use pipetted dilutions")
    df["c"] = pd.to_numeric(df["conc_pct"], errors="coerce") / 100.0
    df = df.dropna(subset=["c"])

    M = dict(juices={},
             provenance=sorted(set(df["raw_csv"] + "  [" + df["brand"].fillna("?") + ", "
                                   + df["operator"].fillna("?") + ", " + df["date"] + "]")))
    for j, g in df.groupby("juice"):
        print(f"\n{j.upper()}  ({len(g)} pipetted points, "
              f"c = {g.c.min():.2f}-{g.c.max():.2f})")
        best, chans = None, {}
        for ch in CHANS:
            y = pd.to_numeric(g[ch], errors="coerce")
            m = y.notna() & (g.c.notna())
            if m.sum() < 4: continue
            c = g.c[m].to_numpy(float); yy = y[m].to_numpy(float)
            o = ols(c, yy); o["quad"] = curvature(c, yy)
            o["curved"] = bool(o["quad"] and o["quad"]["t"] > 2.5)
            # largest c for which a linear model stays inside the handling budget
            idx = np.argsort(c); c, yy = c[idx], yy[idx]
            o["c_linear_max"] = None
            for k in range(len(c), 3, -1):
                f2 = ols(c[:k], yy[:k])
                if max(abs(np.array(f2["resid"]))) < U_LINEAR:
                    o["c_linear_max"] = float(c[k - 1]); break
            chans[ch] = o
            print(f"   {ch}: b1={o['b1']:7.3f}±{o['s_b1']:.3f}  b0={o['b0']:+7.3f}  "
                  f"R2={o['R2']:.4f}  s_yx={o['s_yx']:.4f}  LOD={100*o['LOD']:5.1f}%  "
                  f"{'CURVED' if o['curved'] else 'linear'}"
                  f"  lin to c={o['c_linear_max']}")
            key = (o["curved"], o["LOD"])
            if best is None or key < best[0]: best = (key, ch)
        if not chans:
            print("   too few points for any channel"); continue
        M["juices"][j] = dict(channels=chans, best=best[1])
        print(f"   -> channel chosen: {best[1]}"
              f"{'  (all channels curved)' if chans[best[1]]['curved'] else ''}")

    json.dump(M, open(args.model, "w"), indent=1)
    print(f"\nFROZEN -> {args.model}")


def predict(args):
    M = json.load(open(args.model))
    if args.juice not in M["juices"]:
        sys.exit(f"no calibration for '{args.juice}'. Have: {', '.join(M['juices'])}")
    J  = M["juices"][args.juice]
    ch = args.channel or J["best"]
    if ch not in J["channels"]:
        sys.exit(f"no calibration for {args.juice} on {ch}")
    o = J["channels"][ch]
    print(f"{args.juice}, channel {ch}:  A = {o['b1']:.4f}c + {o['b0']:+.4f}   "
          f"n = {o['n']}, s_yx = {o['s_yx']:.4f} AU, LOQ = {100*o['LOQ']:.1f} %\n")

    pats = None if args.all else list(args.label)
    hit  = lambda L: pats is None or any(fnmatch.fnmatch(L, p) or L == p for p in pats)
    out = []
    for r in rows(args.csvfile):
        if not hit(r["label"]) or r["label"] in ("blank", "dark"): continue
        A = r.get(ch)
        if A is None or not np.isfinite(A):
            print(f"{r['label']}: no {ch} reading"); continue
        m     = max(int(r.get("reads", 3)), 1)
        chat  = (A - o["b0"]) / o["b1"]
        s     = (o["s_yx"] / abs(o["b1"])) * math.sqrt(
                 1 / m + 1 / o["n"] + (A - o["Abar"]) ** 2 / (o["b1"] ** 2 * o["Sxx"]))
        warn  = []
        if chat < o["cmin"] or chat > o["cmax"]:
            warn.append(f"OUTSIDE the calibrated range {o['cmin']:.2f}-{o['cmax']:.2f}")
        if o.get("c_linear_max") and chat > o["c_linear_max"]:
            warn.append(f"beyond the linear limit c = {o['c_linear_max']:.2f}: dilute and remeasure")
        if chat < o["LOQ"]:
            warn.append(f"below LOQ = {100*o['LOQ']:.1f} %: report as '< LOQ', not as a number")
        print(f"{r['label']} fill {r['fill']}:  A({ch[1:]}) = {A:.4f}  ->  "
              f"c = {100*chat:.1f} ± {100*s:.1f} %  (1 s.d., m = {m} reads)")
        print(f"{'':>{len(r['label'])+9}}95 % interval  {100*(chat-1.96*s):.1f} to "
              f"{100*(chat+1.96*s):.1f} %")
        for w in warn:
            print(f"{'':>{len(r['label'])+9}}WARNING: {w}")
        print()
        out.append(dict(label=r["label"], fill=r["fill"], channel=ch, A=round(float(A), 5),
                        c_pct=round(100 * chat, 2), s_pct=round(100 * s, 2),
                        warnings="; ".join(warn)))
    if out and args.out:
        pd.DataFrame(out).to_csv(args.out, index=False); print(f"-> {args.out}")


ap  = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
a1  = sub.add_parser("fit");     a1.set_defaults(fn=fit)
a1.add_argument("--table", default="training_conc.csv")
a1.add_argument("--model", default="model_conc.json")
a2  = sub.add_parser("predict"); a2.set_defaults(fn=predict)
a2.add_argument("csvfile")
a2.add_argument("--juice", required=True)
a2.add_argument("--channel", default="")
a2.add_argument("--label", action="append", default=[])
a2.add_argument("--all", action="store_true")
a2.add_argument("--model", default="model_conc.json")
a2.add_argument("--out", default="conc_predictions.csv")
a = ap.parse_args(); a.fn(a)
