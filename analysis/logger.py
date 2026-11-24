"""
logger.py  -  laptop-side logger for the juice spectrophotometer
-----------------------------------------------------------------
Reads CSV lines from the Nano over USB, adds a laptop timestamp and
the label you are currently using, and writes everything to
    data/raw/YYYY-MM-DD_HHMM_<run_name>.csv

Usage
-----
    python analysis/logger.py <run_name> [--port /dev/cu.usbmodemXXXX]

While it is running, type at the prompt and press Enter:

    apple_f1      set the label; every row from now on carries it
    /w            tell the Nano to switch to the WHITE LED
    /v            tell the Nano to switch to the 405 nm LED
    /d            tell the Nano to turn the LEDs off (dark reading)
    /n            show how many rows have been written so far
    /q            stop and close the file

Anything starting with '/' is sent to the Nano as a command and is NOT
recorded as a label, so you can switch source mid-run without closing
the port or opening the Arduino Serial Monitor.

Close the Arduino Serial Monitor before running this: only one program
can hold the port.

Licence: MIT
"""

import sys
import csv
import threading
import argparse
from pathlib import Path
from datetime import datetime

import serial
from serial.tools import list_ports

BAUD = 115200
OUT_DIR = Path("data/raw")

# Commands the sketch understands. Anything else typed after '/' is refused
# here rather than being sent and silently ignored by the Nano.
COMMANDS = {"w": "white LED", "v": "405 nm LED", "d": "LEDs off (dark)"}

stop_flag = threading.Event()
label_lock = threading.Lock()
current_label = ""
row_count = 0


def find_port(explicit=None):
    """Pick the Nano's serial port."""
    if explicit:
        return explicit
    candidates = [p.device for p in list_ports.comports()
                  if "usbmodem" in p.device or "ACM" in p.device or "USB" in p.device]
    if not candidates:
        sys.exit("No serial port found. Plug the Nano in, or pass --port.")
    if len(candidates) > 1:
        print("Several ports found:")
        for c in candidates:
            print("   ", c)
        sys.exit("Pass the right one with --port.")
    return candidates[0]


def reader(ser, writer, fh):
    """Background thread: every line from the Nano becomes a CSV row."""
    global row_count
    while not stop_flag.is_set():
        try:
            raw = ser.readline()
        except serial.SerialException:
            print("\n[serial closed]")
            stop_flag.set()
            return
        if not raw:
            continue
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        if line.startswith("#"):          # sketch comment, never recorded
            print(f"  [nano] {line}")
            continue
        if line == "read failed":
            print("  [nano] read failed - check the I2C wiring")
            continue
        with label_lock:
            lab = current_label
        writer.writerow([datetime.now().isoformat(timespec="milliseconds"), lab]
                        + line.split(","))
        fh.flush()                        # survive a crash or an unplug
        row_count += 1


def main():
    global current_label, row_count

    ap = argparse.ArgumentParser()
    ap.add_argument("run_name", help="short name for this run, e.g. day0_classification")
    ap.add_argument("--port", default=None)
    args = ap.parse_args()

    port = find_port(args.port)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    out = OUT_DIR / f"{stamp}_{args.run_name}.csv"

    print(f"Port   : {port}")
    print(f"Writing: {out}")

    ser = serial.Serial(port, BAUD, timeout=1)
    # Deliberately NO reset_input_buffer() here. The sketch prints its header
    # about a second after the port opens; flushing the buffer threw it away
    # and every column came out as col0, col1, ...

    fh = out.open("w", newline="")
    writer = csv.writer(fh)

    # First non-empty line from the Nano is the channel header.
    header = ""
    while not header:
        header = ser.readline().decode("utf-8", errors="replace").strip()
    if not header.startswith("F1"):
        print(f"\nWARNING: expected the header to start with F1, got:\n  {header}")
        print("If these are not channel names, reset the Nano and restart.\n")
    writer.writerow(["pc_time", "label"] + header.split(","))
    fh.flush()
    print(f"Header : {header}\n")

    t = threading.Thread(target=reader, args=(ser, writer, fh), daemon=True)
    t.start()

    print("Type a label and press Enter. /w /v /d to switch source, /q to stop.\n")
    try:
        while not stop_flag.is_set():
            try:
                entry = input().strip()
            except EOFError:
                break

            if not entry:
                continue

            if entry.startswith("/"):
                cmd = entry[1:].lower()
                if cmd in ("q", "quit", "exit"):
                    break
                if cmd == "n":
                    print(f"  [{row_count} rows written]")
                    continue
                if cmd in COMMANDS:
                    ser.write(cmd.encode())
                    ser.flush()
                    print(f"  -> Nano: {COMMANDS[cmd]}")
                    continue
                print(f"  unknown command '/{cmd}'. Use /w /v /d /n /q")
                continue

            with label_lock:
                lab = current_label
            stamp = datetime.now().isoformat(timespec="milliseconds")
            writer.writerow([stamp, lab] + line.split(","))
            fh.flush()
            row_count += 1
            print(f"[{row_count:4d}] {lab or '-':<12s} {line}", flush=True)                    
    except KeyboardInterrupt:
        pass
    finally:
        stop_flag.set()
        t.join(timeout=2)
        ser.close()
        fh.close()
        print(f"\nStopped. {row_count} rows -> {out}")


if __name__ == "__main__":
    main()
