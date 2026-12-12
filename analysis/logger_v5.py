"""
logger_v4.py  -  laptop-side logger for the juice spectrophotometer
--------------------------------------------------------------------
Changes from v3
---------------
1. Writes to a LOCAL directory, never straight into a cloud-synced folder.
   v3 wrote to ./data/raw, which lives inside OneDrive. It also called
   fh.flush() after every row, so every ~6 s a write went through the macOS
   File Provider extension. When OneDrive stalls, that write blocks and then
   raises TimeoutError [Errno 60], which killed the reader thread and then
   killed fh.close() on the way out - losing the run.
   The file is now written under ~/spectro_runs/raw and copied into the
   project at the end.
2. Flush is batched (every FLUSH_EVERY rows) and wrapped. A failed flush is
   counted and reported, never fatal. Data already handed to the OS is kept.
3. /g and /t pass through to the TSL2591 (gain and integration time), which
   experiment 15 needs.
4. /s prints where the file is and how many rows are in it.

Usage
-----
    python -u analysis/logger_v4.py <run_name>
    python -u analysis/logger_v4.py <run_name> --port /dev/cu.usbmodem1101
    python -u analysis/logger_v4.py <run_name> --out ~/somewhere/else
    python -u analysis/logger_v4.py <run_name> --no-copy

Commands while running
----------------------
    <text>  set the label carried by every row from now on
    /w      white LED        /v  405 nm LED      /d  LEDs off (dark)
    /g      TSL2591 gain  -> next step (1x, 25x, 428x, 9876x)
    /t      TSL2591 time  -> next step (100, 200, 300, 600 ms)
    /h      ask the board to reprint the CSV header
    /n      row count       /s  status      /q  stop and close

Close the Arduino Serial Monitor first: only one program can hold the port.

Licence: MIT
"""

import sys
import csv
import shutil
import argparse
import threading
from pathlib import Path
from datetime import datetime

import serial
from serial.tools import list_ports

BAUD = 115200
FLUSH_EVERY = 10                       # rows between flushes
LOCAL_DIR = Path.home() / "spectro_runs" / "raw"
CLOUD_MARKERS = ("CloudStorage", "OneDrive", "Dropbox", "Google Drive", "iCloud")

COMMANDS = {
    "w": "white LED",
    "v": "405 nm LED",
    "d": "LEDs off (dark)",
    "G": "AS7343 gain -> next step",
    "g": "TSL2591 gain -> next step",
    "t": "TSL2591 integration -> next step",
    "h": "reprint the CSV header",
    "b": "blank sequence  (white 8s -> 405nm 4s -> red 4s, stores the blank)",
    "m": "measure sequence (same timings, prints live absorbance)",
    "s": "stop a running sequence, all LEDs off",
    "r": "red LED, manual hold",
}

S = {"label": "", "rows": 0, "stop": False, "flush_fail": 0, "since_flush": 0}
LOCK = threading.Lock()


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
    """
    The sketch prints its header in setup(). The Nano has native USB, so
    opening the port does NOT reset it. v3 firmware answers 'h' with a fresh
    header, so ask instead of waiting for a reset; fall back to asking the
    user to press RESET if the board is older.
    """
    print("Asking the board for its header...")
    ser.write(b"h")
    ser.flush()
    skipped = 0
    while True:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if not line:
            continue
        if line.startswith("F1"):
            return line
        skipped += 1
        if skipped % 12 == 0:
            ser.write(b"h")
            ser.flush()
        if skipped in (25, 70):
            print(f"  ...{skipped} lines seen, still no header. Press RESET on the Nano.")


def safe_flush(fh, force=False):
    """Flush at most every FLUSH_EVERY rows, and never let it kill the run."""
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


def reader(ser, writer, fh):
    while not S["stop"]:
        try:
            raw = ser.readline()
        except serial.SerialException:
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

        with LOCK:
            lab = S["label"]
            S["rows"] += 1
            n = S["rows"]
            try:
                writer.writerow(
                    [datetime.now().isoformat(timespec="milliseconds"), lab]
                    + line.split(","))
            except OSError as e:
                print(f"  [disk] write failed: {e}", flush=True)
                continue
            safe_flush(fh)

        print(f"[{n:4d}] {lab or '-':<12s} {line}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_name")
    ap.add_argument("--port", default=None)
    ap.add_argument("--out", default=None,
                    help="directory to write into (default ~/spectro_runs/raw)")
    ap.add_argument("--no-copy", action="store_true",
                    help="do not copy the finished file into ./data/raw")
    args = ap.parse_args()

    out_dir = Path(args.out).expanduser() if args.out else LOCAL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    if in_cloud(out_dir):
        print(f"WARNING: {out_dir} is inside a cloud-synced folder.")
        print("         That is what caused the Errno 60 timeouts. Use --out "
              "to point somewhere local.")

    project_raw = Path("data/raw")
    stamp = f"{datetime.now():%Y-%m-%d_%H%M}"
    out = out_dir / f"{stamp}_{args.run_name}.csv"

    port = find_port(args.port)
    print(f"Port    : {port}")
    print(f"Writing : {out}")
    if not args.no_copy:
        print(f"Will copy to: {project_raw.resolve()} when you type /q")
    print()

    ser = serial.Serial(port, BAUD, timeout=1)
    header = wait_for_header(ser)
    print(f"Header  : {header}\n")

    fh = out.open("w", newline="")
    writer = csv.writer(fh)
    writer.writerow(["pc_time", "label"] + header.split(","))
    safe_flush(fh, force=True)

    t = threading.Thread(target=reader, args=(ser, writer, fh), daemon=True)
    t.start()

    print("Type a label and press Enter. /w /v /d /g /t /h /n /s /q\n")
    try:
        while not S["stop"]:
            try:
                entry = input().strip()
            except EOFError:
                break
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
                if low == "s":
                    with LOCK:
                        print(f"  file  : {out}")
                        print(f"  rows  : {S['rows']}   label: {S['label'] or '-'}")
                        print(f"  flush failures: {S['flush_fail']}", flush=True)
                    continue
                if cmd in COMMANDS:
                    ser.write(cmd.encode())
                    ser.flush()
                    print(f"  -> Nano: {COMMANDS[cmd]}", flush=True)
                    continue
                print(f"  unknown command '/{cmd}'. Use /w /v /d /g /t /h /n /s /q",
                      flush=True)
                continue

            with LOCK:
                S["label"] = entry
            print(f"  label = {entry}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        S["stop"] = True
        t.join(timeout=3)
        try:
            ser.close()
        except Exception:
            pass
        with LOCK:
            try:
                fh.flush()
            except OSError as e:
                print(f"  [disk] final flush failed: {e}")
            try:
                fh.close()
            except OSError as e:
                print(f"  [disk] close failed: {e} - the file on disk is still "
                      f"readable up to the last successful write.")
        print(f"\nStopped. {S['rows']} rows -> {out}")
        if S["flush_fail"]:
            print(f"  {S['flush_fail']} flush timeouts occurred during the run "
                  f"(none fatal).")

        if not args.no_copy:
            try:
                project_raw.mkdir(parents=True, exist_ok=True)
                dest = project_raw / out.name
                shutil.copy2(out, dest)
                print(f"  copied to {dest}")
            except OSError as e:
                print(f"  copy into the project folder failed ({e}).")
                print(f"  The run is safe at {out} - copy it across by hand "
                      f"when OneDrive is responsive.")


if __name__ == "__main__":
    main()
