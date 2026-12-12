"""
autorun_v6.py  -  logger_v5 with the run driven for you
--------------------------------------------------------------------
Everything that worked in logger_v5 is unchanged: the local write
directory, the batched non-fatal flush, the header request, the reader
thread, the copy into the project at the end. What is added:

1. It drives the v4 firmware's sequences instead of you typing them.
   For each sample:  blank (b) -> you swap the cuvette -> measure (m)
   The firmware owns the timing; this just waits for the swap marker
   row that ends each sequence.
2. Labels are set automatically, so every row is tagged before it is
   written. No more relabelling by hand between fills.
3. When the run finishes it closes the file, extracts the features and
   applies the two FROZEN models - model_juice.json and
   model_conc.json - then prints the verdict, saves a figure, and
   pushes a one-line summary to the OLED.

Nothing is ever refitted here. If a model file is missing the run is
still logged; only the verdict is skipped.

Usage
-----
    python -u autorun_v6.py <run_name>
    python -u autorun_v6.py <run_name> --samples apple_100 orange_25
    python -u autorun_v6.py <run_name> --port /dev/cu.usbmodem1101
    python -u autorun_v6.py <run_name> --manual        # logger_v5 behaviour
    python -u autorun_v6.py <run_name> --analyse-only FILE.csv

Interactive, with no --samples: it asks for each sample name, and an
empty name ends the run.

Firmware: spectro_csv_v4.ino. Needs the 'P' handler for the OLED line
(see --no-oled if you have not added it).

Licence: MIT
"""

import sys, csv, json, math, shutil, argparse, threading, time
from pathlib import Path
from datetime import datetime

try:
    import serial
    from serial.tools import list_ports
except ImportError:                       # --analyse-only works without it
    serial = None
    list_ports = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import rows, FEATS                       # noqa: E402

BAUD = 115200
FLUSH_EVERY = 10
LOCAL_DIR = Path.home() / "spectro_runs" / "raw"
CLOUD_MARKERS = ("CloudStorage", "OneDrive", "Dropbox", "Google Drive", "iCloud")
SEQ_TIMEOUT = 60                      # s; a b/m sequence takes ~17 s

COMMANDS = {
    "w": "white LED",
    "v": "405 nm LED",
    "r": "red LED, manual hold",
    "d": "LEDs off (dark)",
    "b": "blank sequence",
    "m": "measure sequence",
    "s": "stop a running sequence",
    "G": "AS7343 gain -> next step",
    "g": "TSL2591 gain -> next step",
    "t": "TSL2591 integration -> next step",
    "h": "reprint the CSV header",
}

S = {"label": "", "rows": 0, "stop": False, "flush_fail": 0, "since_flush": 0}
LOCK = threading.Lock()
SWAP = threading.Event()              # set by the reader on a swap marker row


# ------------------------------------------------- unchanged from v5
def in_cloud(path: Path) -> bool:
    s = str(path.resolve())
    return any(m in s for m in CLOUD_MARKERS)


def find_port(explicit=None):
    if explicit:
        return explicit
    ports = [p.device for p in list_ports.comports()
             if "usbmodem" in p.device or "ACM" in p.device or "usbserial" in p.device]
    if not ports:
        sys.exit("No serial port found. Plug the Nano in, or pass --port.")
    if len(ports) > 1:
        print("Several ports found:")
        for p in ports:
            print("   ", p)
        sys.exit("Choose one with --port.")
    return ports[0]


def wait_for_header(ser):
    print("Asking the board for its header...")
    ser.write(b"h"); ser.flush()
    skipped = 0
    while True:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if not line:
            continue
        if line.startswith("F1"):
            return line
        skipped += 1
        if skipped % 12 == 0:
            ser.write(b"h"); ser.flush()
        if skipped in (25, 70):
            print(f"  ...{skipped} lines seen, still no header. Press RESET on the Nano.")


def safe_flush(fh, force=False):
    S["since_flush"] += 1
    if not force and S["since_flush"] < FLUSH_EVERY:
        return
    S["since_flush"] = 0
    try:
        fh.flush()
    except OSError as e:
        S["flush_fail"] += 1
        if S["flush_fail"] in (1, 5, 20):
            print(f"  [disk] flush failed ({e.__class__.__name__}: {e}). "
                  f"Continuing - rows are still being written.", flush=True)


def reader(ser, writer, fh, quiet=False):
    while not S["stop"]:
        try:
            raw = ser.readline()
        except Exception:
            print("\n[serial closed]", flush=True)
            S["stop"] = True
            return
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        if line.startswith("#"):
            print(f"  [nano] {line}", flush=True)
            continue
        if line == "read failed":
            print("  [nano] read failed - check the I2C wiring", flush=True)
            continue

        parts = line.split(",")
        with LOCK:
            lab = S["label"]
            S["rows"] += 1
            n = S["rows"]
            try:
                writer.writerow(
                    [datetime.now().isoformat(timespec="milliseconds"), lab] + parts)
            except OSError as e:
                print(f"  [disk] write failed: {e}", flush=True)
                continue
            safe_flush(fh)

        # the v4 firmware ends every b/m sequence with a row whose src is 'swap'
        if parts and parts[-1].strip() == "swap":
            SWAP.set()

        if not quiet:
            print(f"[{n:4d}] {lab or '-':<12s} {line}", flush=True)


# ------------------------------------------------------- automation
def set_label(text):
    with LOCK:
        S["label"] = text


def run_sequence(ser, cmd, label, what):
    """send b or m, wait for the firmware's swap marker, return True on success"""
    set_label(label)
    SWAP.clear()
    ser.write(cmd.encode()); ser.flush()
    print(f"\n  -> {what} as '{label}' ...", flush=True)
    t0 = time.time()
    while not SWAP.is_set():
        if S["stop"]:
            return False
        if time.time() - t0 > SEQ_TIMEOUT:
            print(f"  TIMEOUT: no swap marker after {SEQ_TIMEOUT} s. "
                  f"Is the firmware spectro_csv_v4.ino?", flush=True)
            return False
        time.sleep(0.1)
    set_label("")
    print(f"  {what} done ({time.time() - t0:.0f} s)", flush=True)
    return True


def oled(ser, text, enabled=True):
    if not enabled:
        return
    try:
        ser.write(("P" + text[:38] + "\n").encode()); ser.flush()
    except Exception as e:
        print(f"  (OLED write failed: {e})", flush=True)


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def drive(ser, samples, oled_on, blank_between=True):
    """
    One prompt, same every run. At the prompt you type:

        <name>   measure that sample   (prompts you to fill, then sends m)
        b        run a blank           (prompts you to fill with water)
        d        dark reading
        /x       pass the raw letter x straight to the Nano
        Enter    finish the run

    So a calibration series is  b, p_1, p_0.9, p_0.8 ... b
    and a classification run is b, apple, b, orange, b  - the same
    command line either way, you just decide at the prompt.

    --samples still works and is treated as a queue of names to measure;
    with blank_between it inserts a blank before each one.
    """
    done = []
    queue = []
    for nm in samples:
        if blank_between:
            queue.append("b")
        queue.append(nm)
    if samples and not blank_between:
        queue.insert(0, "b")

    while True:
        if queue:
            entry = queue.pop(0)
            print(f"\n> {entry}")
        else:
            entry = ask("\n> sample name, or b for a blank, Enter to finish: ")
            if not entry:
                break

        if entry.startswith("/"):
            raw = entry[1:]
            if raw:
                ser.write(raw.encode()); ser.flush()
                print(f"  -> Nano: {COMMANDS.get(raw, raw)}")
            continue

        if entry.lower() in ("b", "blank"):
            oled(ser, "Fill with water", oled_on)
            ask("  Fill the cuvette with WATER to the mark, marked face to "
                "the LEDs, then press Enter ")
            run_sequence(ser, "b", "blank", "blank sequence")
            continue

        if entry.lower() in ("d", "dark"):
            set_label("dark")
            ser.write(b"d"); ser.flush()
            ask("  Dark: logging with the LEDs off. Press Enter to stop ")
            set_label("")
            continue

        oled(ser, "Insert " + entry[:20], oled_on)
        ask(f"  Rinse twice with {entry}, fill to the mark, then press Enter ")
        if not run_sequence(ser, "m", entry, "measure sequence"):
            break
        done.append(entry)

    if done:
        oled(ser, "Closing blank", oled_on)
        if ask("\n  Closing blank: refill with WATER and press Enter "
               "(or s to skip) ").lower() != "s":
            run_sequence(ser, "b", "blank", "closing blank")
    return done


# -------------------------------------------------------- analysis
def classify(csvfile, name, mdir):
    """-> dict. Uses the FROZEN models only; never refits."""
    import numpy as np
    out = {"sample": name, "raw_csv": Path(csvfile).name}
    mj, mc = mdir / "model_juice.json", mdir / "model_conc.json"
    if not mj.exists():
        print(f"  no {mj.name}: run  classifier.py fit  first")
        return out

    M = json.load(open(mj))
    mu = {c: np.array([np.nan if v is None else v for v in M["mu"][c]])
          for c in M["classes"]}
    s2, classes = np.array(M["s2"]), M["classes"]
    chi = {int(k): v for k, v in M.get(
        "chi2_999", {1: 10.828, 2: 13.816, 3: 16.266, 4: 18.467}).items()}

    cand = [r for r in rows(csvfile) if r["label"] == name]
    if not cand:
        print(f"  no fills labelled {name}")
        return out
    r = cand[0]
    x = np.array([r[f] for f in FEATS], float)
    use = np.isfinite(x) & np.all([np.isfinite(mu[c]) for c in classes], 0)
    if use.sum() < 2:
        print("  too dilute to classify (A(690) below the ratio threshold)")
        return out

    d2 = {c: float((((x[use] - mu[c][use]) ** 2) / s2[use]).sum()) for c in classes}
    mn = min(d2.values())
    w = {c: math.exp(-(d2[c] - mn) / 2) for c in classes}
    Z = sum(w.values())
    P = {c: w[c] / Z for c in classes}
    best = max(P, key=P.get)
    nomatch = mn > chi.get(int(use.sum()), 18.467)

    print("  " + "  ".join(f"{c} {100*P[c]:.1f}%" for c in classes))
    print(f"  -> {'UNKNOWN (no match)' if nomatch else best.upper()}")
    out.update(juice=None if nomatch else best, no_match=bool(nomatch),
               P={c: round(P[c], 5) for c in classes},
               features={f: (None if not np.isfinite(r[f]) else round(float(r[f]), 5))
                         for f in FEATS})
    if nomatch or not mc.exists():
        return out

    K = json.load(open(mc))
    if best not in K["juices"]:
        return out
    Jc = K["juices"][best]; ch = Jc["best"]; o = Jc["channels"][ch]
    A = r.get(ch)
    if A is None or not np.isfinite(A):
        return out
    m = max(int(r.get("reads", 3)), 1)
    chat = (A - o["b0"]) / o["b1"]
    sd = (o["s_yx"] / abs(o["b1"])) * math.sqrt(
        1/m + 1/o["n"] + (A - o["Abar"])**2 / (o["b1"]**2 * o["Sxx"]))
    warn = []
    if chat < o["cmin"] or chat > o["cmax"]:
        warn.append(f"outside the calibrated range "
                    f"{100*o['cmin']:.0f}-{100*o['cmax']:.0f} %")
    if o.get("c_linear_max") and chat > o["c_linear_max"]:
        warn.append(f"beyond the linear limit {100*o['c_linear_max']:.0f} %: dilute")
    if chat < o["LOQ"]:
        warn.append(f"below LOQ {100*o['LOQ']:.1f} %: report as '< LOQ'")
    print(f"  {100*chat:.1f} +/- {100*sd:.1f} %   "
          f"(95 %: {100*(chat-1.96*sd):.1f} to {100*(chat+1.96*sd):.1f} %)  via {ch}")
    for v in warn:
        print(f"  WARNING: {v}")
    out.update(conc_pct=round(100*chat, 2), conc_sd_pct=round(100*sd, 2),
               conc_ci95=[round(100*(chat-1.96*sd), 2), round(100*(chat+1.96*sd), 2)],
               conc_channel=ch, warnings=warn)
    return out


def figure(csvfile, names, results):
    try:
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        return
    allr = rows(csvfile)
    fig, ax = plt.subplots(1, 2, figsize=(9.5, 3.5))
    WL = [450, 515, 600, 690]
    for nm in names:
        c = [r for r in allr if r["label"] == nm]
        if not c:
            continue
        r = c[0]
        ax[0].plot(WL, [r["A450"], r["A515"], r["A600"], r["A690"]],
                   "o-", ms=5, label=nm)
    ax[0].set(xlabel="wavelength / nm", ylabel="A", title="(a) spectra")
    ax[0].grid(alpha=.3); ax[0].legend(fontsize=8)
    lab, val = [], []
    for res in results:
        if res.get("conc_pct") is not None:
            lab.append(f"{res['sample']}\n{res.get('juice','?')}")
            val.append((res["conc_pct"], res.get("conc_sd_pct", 0)))
    if val:
        ax[1].bar(range(len(val)), [v[0] for v in val],
                  yerr=[1.96*v[1] for v in val], capsize=4, color="#0e8388")
        ax[1].set_xticks(range(len(val))); ax[1].set_xticklabels(lab, fontsize=8)
        ax[1].set(ylabel="concentration / %", title="(b) 95 % intervals")
        ax[1].grid(alpha=.3, axis="y")
    fig.tight_layout()
    png = Path(csvfile).with_name(Path(csvfile).stem + "_result.png")
    fig.savefig(png, dpi=150); plt.close(fig)
    print(f"  figure -> {png}")


# ------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_name")
    ap.add_argument("--port", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-copy", action="store_true")
    ap.add_argument("--samples", nargs="*", default=[],
                    help="sample names to run through, in order")
    ap.add_argument("--no-blank-between", action="store_true",
                    help="one blank at the start and one at the end only - "
                         "for a calibration series")
    ap.add_argument("--manual", action="store_true",
                    help="no automation: behave exactly like logger_v5")
    ap.add_argument("--no-oled", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="do not echo every row")
    ap.add_argument("--models", default=".", help="where model_*.json live")
    ap.add_argument("--analyse-only", default="",
                    help="skip the hardware, analyse this CSV")
    args = ap.parse_args()
    mdir = Path(args.models).expanduser()

    if args.analyse_only:
        f = args.analyse_only
        names = sorted({r["label"] for r in rows(f)
                        if r["label"] not in ("blank", "dark", "swap")})
        res = [classify(f, n, mdir) for n in names]
        figure(f, names, res)
        json.dump(res, open(Path(f).with_suffix(".result.json"), "w"), indent=1)
        return

    out_dir = Path(args.out).expanduser() if args.out else LOCAL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    if in_cloud(out_dir):
        print(f"WARNING: {out_dir} is inside a cloud-synced folder.")
        print("         Use --out to point somewhere local.")

    project_raw = Path("data/raw")
    stamp = f"{datetime.now():%Y-%m-%d_%H%M}"
    out = out_dir / f"{stamp}_{args.run_name}.csv"

    if serial is None:
        sys.exit("pyserial is missing:  pip install pyserial")
    port = find_port(args.port)
    print(f"Port    : {port}")
    print(f"Writing : {out}\n")

    ser = serial.Serial(port, BAUD, timeout=1)
    header = wait_for_header(ser)
    print(f"Header  : {header}\n")

    fh = out.open("w", newline="")
    writer = csv.writer(fh)
    writer.writerow(["pc_time", "label"] + header.split(","))
    safe_flush(fh, force=True)

    t = threading.Thread(target=reader, args=(ser, writer, fh, args.quiet),
                         daemon=True)
    t.start()

    names = []
    try:
        if args.manual:
            print("Manual mode. Type a label, or /b /m /w /v /r /d /g /t /G /h /n /s /q\n")
            while not S["stop"]:
                entry = ask("")
                if not entry:
                    continue
                if entry.startswith("/"):
                    cmd = entry[1:]
                    low = cmd.lower()
                    if low in ("q", "quit", "exit"):
                        break
                    if low == "n":
                        with LOCK:
                            print(f"  [{S['rows']} rows]", flush=True)
                        continue
                    if low == "status":
                        with LOCK:
                            print(f"  file  : {out}\n  rows  : {S['rows']}   "
                                  f"label: {S['label'] or '-'}", flush=True)
                        continue
                    if cmd in COMMANDS:
                        ser.write(cmd.encode()); ser.flush()
                        print(f"  -> Nano: {COMMANDS[cmd]}", flush=True)
                        continue
                    print(f"  unknown command '/{cmd}'", flush=True)
                    continue
                set_label(entry)
                print(f"  label = {entry}", flush=True)
        else:
            oled(ser, "Ready", not args.no_oled)
            names = drive(ser, args.samples, not args.no_oled,
                          blank_between=not args.no_blank_between)
    except KeyboardInterrupt:
        pass
    finally:
        S["stop"] = True
        t.join(timeout=3)
        try:
            ser.write(b"d"); ser.flush()      # leave every LED off
        except Exception:
            pass
        with LOCK:
            for fn in (fh.flush, fh.close):
                try:
                    fn()
                except OSError as e:
                    print(f"  [disk] {fn.__name__} failed: {e}")
        print(f"\nStopped. {S['rows']} rows -> {out}")
        if S["flush_fail"]:
            print(f"  {S['flush_fail']} flush timeouts occurred (none fatal).")

    # ---------------- analysis ----------------
    results = []
    if names:
        print("\n" + "=" * 58)
        for nm in names:
            print(f"{nm}:")
            results.append(classify(out, nm, mdir))
        print("=" * 58)
        figure(out, names, results)
        json.dump(results, open(out.with_suffix(".result.json"), "w"), indent=1)
        print(f"  verdict -> {out.with_suffix('.result.json')}")

        if not args.no_oled and results:
            last = results[-1]
            txt = (last.get("juice") or "NO MATCH").upper()
            if last.get("conc_pct") is not None:
                txt += f" {last['conc_pct']:.0f}%"
            try:
                s2 = serial.Serial(port, BAUD, timeout=2)
                time.sleep(2.0)
                s2.write(("P" + txt + "\n").encode())
                s2.close()
            except Exception as e:
                print(f"  (could not reopen the port for the OLED: {e})")

    if not args.no_copy:
        try:
            project_raw.mkdir(parents=True, exist_ok=True)
            dest = project_raw / out.name
            shutil.copy2(out, dest)
            print(f"  copied to {dest}")
        except OSError as e:
            print(f"  copy into the project folder failed ({e}).")
            print(f"  The run is safe at {out}.")


if __name__ == "__main__":
    main()
