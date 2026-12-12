#!/usr/bin/env python3
"""
classifier.py  -  fit, freeze and apply the juice classifier.

  python3 classifier.py fit     [--table training_table.csv] [--model model.json]
  python3 classifier.py predict UNKNOWNS.csv --label u1 --label u2 ...
  python3 classifier.py predict UNKNOWNS.csv --all          # every label in the file

MODEL.  Diagonal linear discriminant analysis on four ratio features:

    r1 = A(450)/A(690)   r2 = A(515)/A(690)   r3 = A(405)/A(690)   r4 = S/A(690)

Each class c has a mean vector mu_c.  The spread is a single POOLED
within-class variance per feature, shared by all classes:

    s_k^2 = SUM_c SUM_i (x_ik - mu_ck)^2 / (N - C)

Pooled (not per-class) because each class has only a handful of independent
fills, so a per-class variance would be 50 % uncertain at n = 3
(sigma_s/s = 1/sqrt(2(n-1))).  Pooling buys degrees of freedom.

Standardised squared distance (Mahalanobis, diagonal):

    d_c^2(x) = SUM_k (x_k - mu_ck)^2 / s_k^2

With equal priors the posterior probability is the softmax of -d^2/2:

    P(c|x) = exp(-d_c^2/2) / SUM_j exp(-d_j^2/2)

OUTLIER TEST.  If x really came from class c, d_c^2 follows chi-square with
4 degrees of freedom.  min_c d_c^2 > 18.47 (the 99.9th percentile) means the
sample is unlike every training juice: the model reports NO MATCH rather than
forcing one of three answers.  This is what stops a blind unknown that is, say,
blackcurrant being confidently called orange.
"""
import argparse, json, os, sys, math, fnmatch
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import rows, FEATS

# 99.9th percentile of chi-square, indexed by degrees of freedom
CHI2_999  = {1: 10.828, 2: 13.816, 3: 16.266, 4: 18.467}
VAR_FLOOR = 1e-8


# ----------------------------------------------------------------- fit
def fit(args):
    df = pd.read_csv(args.table)
    df = df[df["exclude"].fillna("").astype(str).str.strip() == ""]
    df = df.dropna(subset=["r1", "r2"])          # r3/r4 may be absent in old runs
    for col in FEATS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if df.empty:
        sys.exit("no usable rows in the table")

    classes = sorted(df["juice"].unique())
    X = {c: df[df["juice"] == c][FEATS].to_numpy(float) for c in classes}
    # nanmean / pooled nan-variance: a run taken before the TSL was tuned has no
    # S, so r4 is missing there.  Those rows still train r1-r3.
    mu   = {c: np.nanmean(X[c], 0) for c in classes}
    N, C = sum(len(X[c]) for c in classes), len(classes)
    rss  = np.nansum([np.nansum((X[c] - mu[c]) ** 2, 0) for c in classes], 0)
    nfin = np.sum([np.isfinite(X[c]).sum(0) for c in classes], 0)
    s2   = np.maximum(rss / np.maximum(nfin - C, 1), VAR_FLOOR)

    model = dict(features=FEATS, classes=classes,
                 mu={c: [None if not np.isfinite(v) else float(v) for v in mu[c]] for c in classes},
                 s2=s2.tolist(), n={c: int(len(X[c])) for c in classes},
                 n_feat=[int(v) for v in nfin], chi2_999=CHI2_999,
                 provenance=sorted(set(df["raw_csv"] + "  [" + df["venue"] + " " + df["brand"].fillna("?")
                                     + ", " + df["operator"].fillna("?") + ", " + df["date"] + "]")))

    print(f"classes: {', '.join(f'{c} (n={len(X[c])})' for c in classes)}")
    print("pooled within-class SD per feature:")
    for k, f in enumerate(FEATS):
        print(f"   {f}  s = {math.sqrt(s2[k]):.5f}   (from {nfin[k]} fills, "
              f"{max(nfin[k]-C,1)} dof)")
    print("\nclass means:")
    print("   " + "class".ljust(11) + "".join(f.rjust(11) for f in FEATS))
    for c in classes:
        print("   " + c.ljust(11) +
              "".join(("       n/a" if not np.isfinite(v) else f"{v:11.4f}") for v in mu[c]))

    # pairwise separation in pooled-SD units
    print("\npairwise separation  D = sqrt(sum_k (mu_ak-mu_bk)^2 / s_k^2):")
    for i in range(C):
        for j in range(i + 1, C):
            dd = ((mu[classes[i]] - mu[classes[j]]) ** 2) / s2
            d  = math.sqrt(np.nansum(dd))
            print(f"   {classes[i]:>9s} vs {classes[j]:<9s}  D = {d:8.1f}")

    # leave-one-out
    allX = np.vstack([X[c] for c in classes])
    ally = sum([[c] * len(X[c]) for c in classes], [])
    ok, conf = 0, {a: {b: 0 for b in classes} for a in classes}
    for i in range(len(allX)):
        tr = [(ally[j], allX[j]) for j in range(len(allX)) if j != i]
        m2 = {c: np.nanmean([v for y, v in tr if y == c], 0) for c in classes}
        rs = np.nansum([np.nansum((np.array([v for y, v in tr if y == c]) - m2[c]) ** 2, 0)
                        for c in classes], 0)
        nf = np.sum([np.isfinite(np.array([v for y, v in tr if y == c])).sum(0)
                     for c in classes], 0)
        v2 = np.maximum(rs / np.maximum(nf - C, 1), VAR_FLOOR)
        d2 = {c: float(np.nansum(((allX[i] - m2[c]) ** 2) / v2)) for c in classes}
        pred = min(d2, key=d2.get)
        conf[ally[i]][pred] += 1
        ok += pred == ally[i]
    print(f"\nleave-one-out accuracy: {ok}/{len(allX)} = {100*ok/len(allX):.1f} %")
    print("   confusion (row = truth, col = predicted)")
    print("   " + "".ljust(11) + "".join(c.rjust(11) for c in classes))
    for a in classes:
        print("   " + a.ljust(11) + "".join(f"{conf[a][b]:11d}" for b in classes))
    model["loo"] = [ok, len(allX)]

    print("\ntrained on:")
    for s in model["provenance"]:
        print("   " + s)
    json.dump(model, open(args.model, "w"), indent=1)
    print(f"\nFROZEN -> {args.model}")
    print("Do not refit after the unknowns are measured. That is what makes the trial blind.")


# ------------------------------------------------------------- predict
def predict(args):
    M  = json.load(open(args.model))
    mu = {c: np.array([np.nan if v is None else v for v in M["mu"][c]])
          for c in M["classes"]}
    s2 = np.array(M["s2"]); classes = M["classes"]

    allrows = rows(args.csvfile)
    pats = None if args.all else list(args.label)
    hit  = lambda L: pats is None or any(fnmatch.fnmatch(L, p) or L == p for p in pats)
    if pats:
        missing = [p for p in pats if not any(hit_ for hit_ in
                   [fnmatch.fnmatch(r["label"], p) or r["label"] == p for r in allrows] if hit_)]
        if missing:
            sys.exit(f"labels not found in {args.csvfile}: {', '.join(missing)}")

    print(f"model: {args.model}   frozen on {len(M['provenance'])} runs, "
          f"LOO {M['loo'][0]}/{M['loo'][1]}\n")
    out = []
    for r in allrows:
        if not hit(r["label"]):
            continue
        if r.get("skip"):
            print(f"{r['label']} fill {r['fill']}: EXCLUDED - {r['skip']}"); continue
        x    = np.array([r[f] for f in FEATS], float)
        use  = np.isfinite(x) & np.all([np.isfinite(mu[c]) for c in classes], 0)
        if use.sum() < 2:
            print(f"{r['label']} fill {r['fill']}: EXCLUDED - fewer than two "
                  f"usable features\n"); continue
        gone = [f for f, u in zip(FEATS, use) if not u]
        d2 = {c: float((((x[use] - mu[c][use]) ** 2) / s2[use]).sum()) for c in classes}
        mn = min(d2.values())
        cut = M.get("chi2_999", CHI2_999)[str(int(use.sum()))] \
              if isinstance(list(M.get("chi2_999", CHI2_999).keys())[0], str) \
              else M.get("chi2_999", CHI2_999)[int(use.sum())]
        w  = {c: math.exp(-(d2[c] - mn) / 2) for c in classes}
        Z  = sum(w.values())
        P  = {c: w[c] / Z for c in classes}
        best = max(P, key=P.get)
        flag = "  *** NO MATCH: unlike every training juice ***" if mn > cut else ""
        print(f"{r['label']} fill {r['fill']}:  " +
              "   ".join(f"{c} {100*P[c]:6.2f} %" for c in classes))
        print(f"{'':>{len(r['label'])+9}}d^2: " +
              "   ".join(f"{c} {d2[c]:8.2f}" for c in classes) + flag)
        if gone:
            print(f"{'':>{len(r['label'])+9}}features used: "
                  f"{', '.join(f for f, u in zip(FEATS, use) if u)}  "
                  f"(no {', '.join(gone)})")
        print(f"{'':>{len(r['label'])+9}}-> {best.upper()}"
              f"   (A690 = {r['A690']:.4f}, S = {r['S']:.4f})\n")
        out.append(dict(label=r["label"], fill=r["fill"], predicted=best,
                        **{f"P_{c}": round(P[c], 5) for c in classes},
                        **{f"d2_{c}": round(d2[c], 3) for c in classes},
                        no_match=int(mn > cut), n_features=int(use.sum()),
                        **{f: round(float(r[f]), 6) for f in FEATS}))
    if out and args.out:
        pd.DataFrame(out).to_csv(args.out, index=False)
        print(f"-> {args.out}")
    if out:
        print("Write these predictions down BEFORE the key is revealed.")


ap  = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
a1  = sub.add_parser("fit");     a1.set_defaults(fn=fit)
a1.add_argument("--table", default="training_table.csv")
a1.add_argument("--model", default="model.json")
a2  = sub.add_parser("predict"); a2.set_defaults(fn=predict)
a2.add_argument("csvfile")
a2.add_argument("--label", action="append", default=[])
a2.add_argument("--all", action="store_true")
a2.add_argument("--model", default="model.json")
a2.add_argument("--out", default="blind_predictions.csv")
a = ap.parse_args(); a.fn(a)
