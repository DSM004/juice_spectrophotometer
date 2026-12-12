"""
features.py  -  turn one logger CSV into one feature row per fill.

Shared by build_table.py and predict.py so the blind trial is guaranteed to be
processed exactly the same way as the training data.

Feature definitions (all concentration-independent to first order, because every
one is a RATIO of two absorbances -> the c*l factor in Beer-Lambert cancels):

    r1 = A(450) / A(690)        white LED
    r2 = A(515) / A(690)        white LED
    r3 = A(405) / A(690)        405 nm LED numerator, white LED denominator
    r4 = S      / A(690)        scatter per unit absorbance

A(690) is the common denominator because it is the flattest channel across the
three juices, so it behaves as an internal reference.
"""
import numpy as np, pandas as pd

CH = ["F1","F2","FZ","F3","F4","F5","FY","FXL","F6","F7","F8","NIR"]
WL = {"F1":405,"F2":425,"FZ":450,"F3":475,"F4":515,"F5":550,"FY":555,
      "FXL":600,"F6":640,"F7":690,"F8":745,"NIR":855}

# a fill whose A(690) is below this has too small a denominator: the ratio
# uncertainty blows up (sigma_r/r = sqrt((s1/A1)^2+(s2/A2)^2)).  Drop it.
A690_MIN = 0.020

FEATS = ["r1","r2","r3","r4"]


def load(path):
    d = pd.read_csv(path)
    d = d[d.F1 != "F1"].copy()                       # drop repeated headers
    for c in CH + ["temp_c","tsl_full","gain","tsl_gain","tsl_ms"]:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce")
    if "tsl_full" not in d.columns:
        d["tsl_full"] = np.nan
    # normalise labels: "o-0.5" and "o_0.5" are the same sample, typed twice
    d["label"] = (d["label"].fillna("x").astype(str).str.strip()
                            .str.replace("-", "_", regex=False))
    d["t"]     = pd.to_datetime(d["pc_time"])
    d["sec"]   = (d.t - d.t.iloc[0]).dt.total_seconds()
    return d.dropna(subset=["FXL"])


def _groups(d):
    """Consecutive reads sharing (label, src, gain) = one fill."""
    g, cur = [], None
    for i, r in d.iterrows():
        k = (r["label"], r["src"], r["gain"])
        if k != cur:
            g.append([k, []]); cur = k
        g[-1][1].append(i)
    return [(k, ix) for k, ix in g if k[0] not in ("swap", "sswap")]


TSL_MIN_USABLE = 100.0   # a run whose TSL never exceeds this was not tuned:
                         # treat S as missing rather than as a real zero


def absorbances(path):
    """
    -> {src: {group_label_with_index: {channel: A, 'S': scatter, 'n': reads}}}
    Blank is time-interpolated between the bracketing blank groups.
    """
    d = load(path); G = _groups(d); out = {}
    for src in sorted(set(d["src"])):
        bl = [(k, ix) for k, ix in G if k[1] == src and k[0] == "blank"]
        if not bl:
            continue
        # the gain the blanks were mostly taken at = the gain for this source
        gain = max({k[2] for k, ix in bl},
                   key=lambda gg: sum(len(ix) for k, ix in bl if k[2] == gg))
        sub  = [(k, ix) for k, ix in G if k[1] == src and k[2] == gain]
        dk   = sum([ix for k, ix in G if k[0] == "dark" and k[1] == src], [])
        dark  = {c: (d.loc[dk][c].mean() if dk else 0.0) for c in CH}
        blanks = [(d.loc[ix].sec.mean(),
                   {c: d.loc[ix][c].mean() for c in CH},
                   d.loc[ix].tsl_full.mean(),
                   d.loc[ix]["tsl_gain"].mean() if "tsl_gain" in d else np.nan)
                  for k, ix in sub if k[0] == "blank"]

        def b_at(t, j):
            if len(blanks) == 1:            return blanks[0][j]
            if t <= blanks[0][0]:           return blanks[0][j]
            if t >= blanks[-1][0]:          return blanks[-1][j]
            for A, B in zip(blanks, blanks[1:]):
                if A[0] <= t <= B[0]:
                    w = (t - A[0]) / (B[0] - A[0])
                    if j == 1:
                        return {c: A[1][c] + (B[1][c] - A[1][c]) * w for c in CH}
                    if j == 3:
                        return A[3] if w < 0.5 else B[3]
                    return A[2] + (B[2] - A[2]) * w

        res, seen = {}, {}
        for k, ix in sub:
            nm = k[0]
            if nm in ("blank", "dark"):
                continue
            seen[nm] = seen.get(nm, 0) + 1
            s = d.loc[ix]; t = s.sec.mean()
            b, bT, bG = b_at(t, 1), b_at(t, 2), b_at(t, 3)
            A = {c: -np.log10(max(s[c].mean() - dark[c], 1e-6) /
                              max(b[c]       - dark[c], 1e-6)) for c in CH}
            # scatter index, referenced to the SAME-SESSION blank (the TSL dark
            # is not transferable between sessions - it moved 5100 -> 14300).
            # Usable only if the TSL was actually reading AND its gain did not
            # change between this sample and the blank it is referenced to.
            sG  = s["tsl_gain"].mean() if "tsl_gain" in s else np.nan
            okT = (np.isfinite(bT) and bT > TSL_MIN_USABLE
                   and (not np.isfinite(bG) or not np.isfinite(sG) or bG == sG))
            # Normalise by the TSL's own gain x integration time, so S is
            # comparable between sessions that used different TSL settings
            # (2 Dec 9876x/600 ms vs 4 Dec 9876x/100 ms differ by 6x otherwise).
            sMs = s["tsl_ms"].mean() if "tsl_ms" in s else np.nan
            scale = (sG * sMs) / 1e6 if (np.isfinite(sG) and np.isfinite(sMs)) else np.nan
            A["S"] = ((s.tsl_full.mean() - bT) /
                      max(b["FXL"] - dark["FXL"], 1) / scale) if (okT and np.isfinite(scale)
                                                                  and scale > 0) else np.nan
            A["n"] = len(ix)
            res[f"{nm}#{seen[nm]}"] = A
        out[src] = dict(res=res, gain=gain, dark=dark,
                        blank_fxl=[x[1]["FXL"] for x in blanks],
                        blank_tsl=[x[2] for x in blanks],
                        temp=float(d[d.src == src].temp_c.mean()))
    return out


def rows(path, white="white", violet="v405"):
    """
    -> list of dicts, one per fill, with raw absorbances and the four features.
    Fills are paired between the two sources by label and occurrence order.
    """
    A = absorbances(path)
    if white not in A:
        raise SystemExit(f"{path}: no '{white}' source with blanks")
    V = A.get(violet, {}).get("res", {})
    out = []
    for key, a in A[white]["res"].items():
        base, idx = key.split("#")
        a690 = a["F7"]
        # A(690) too small -> the RATIO features are meaningless (exploding
        # denominator), but the absorbances themselves are still good data and
        # are kept for the concentration model.
        weak = a690 < A690_MIN
        v  = V.get(key, {})
        a405 = v.get("F1", np.nan)
        nan = float("nan")
        r = dict(label=base, fill=int(idx),
                 skip="" if not weak else f"A(690)={a690:.4f} < {A690_MIN}",
                 weak=bool(weak),
                 A450=a["FZ"], A515=a["F4"], A600=a["FXL"], A690=a690,
                 A405=a405, S=a["S"],
                 r1=nan if weak else a["FZ"] / a690,
                 r2=nan if weak else a["F4"] / a690,
                 r3=nan if (weak or not np.isfinite(a405)) else a405 / a690,
                 r4=nan if (weak or not np.isfinite(a["S"])) else a["S"] / a690,
                 gain_w=A[white]["gain"],
                 gain_v=A.get(violet, {}).get("gain", np.nan),
                 temp_c=A[white]["temp"], reads=a["n"])
        out.append(r)
    return out
