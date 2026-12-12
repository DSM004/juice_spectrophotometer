"""
logger.py  -  laptop-side logger for the juice spectrophotometer
-----------------------------------------------------------------
Reads CSV lines from the Nano over USB, adds a laptop timestamp and the
label you are currently using, prints every row to the terminal, and
writes everything to

    data/raw/YYYY-MM-DD_HHMM_<run_name>.csv

Usage
-----
    python -u analysis/logger.py <run_name>
    python -u analysis/logger.py <run_name> --port /dev/cu.usbmodem1101

While it runs, type at the prompt and press Enter:

    apple_f1     set the label; every row from now on carries it
    /w           switch the Nano to the WHITE LED
    /v           switch the Nano to the 405 nm LED
    /d           LEDs off, settings unchanged  -> dark reading
    /n           how many rows so far
    /q           stop and close the file

Close the Arduino Serial Monitor first: only one program can hold the port.

Licence: MIT
"""

import sys
import csv
import time
import argparse
import threading
from pathlib import Path
from datetime import datetime

import serial
from serial.tools import list_ports

BAUD = 115200
OUT_DIR = Path("data/raw")
COMMANDS = {"w": "white LED", "v": "405 nm LED", "d": "LEDs off (dark)",
            "g": "TSL2591 gain -> next step",
            "t": "TSL2591 integration -> next step"}

# All shared state lives in one dict. Threads mutate its keys, which means
# no 'global' declarations anywhere and no UnboundLocalError surprises.
S = {"label": "", "rows": 0, "stop": False}
LOCK = threading.Lock()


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


KNOWN = ("F1,F2,FZ,F3,F4,F5,FY,FXL,F6,F7,F8,NIR,VIS,"
         "led,gain,atime,astep,src")


def wait_for_header(ser, tries=6):
    """
    Ask the sketch for its header instead of hoping to catch the one it
    printed at boot.

    The Nano 33 BLE has native USB, so opening the port does NOT reset the
    board. If the sketch has been running since the last upload, its one-off
    header line went out long ago. Firmware v2.1 reprints it on 'h', which
    removes the race entirely.

    Falls back to the known column names if the sketch is older and does not
    understand 'h' - but says loudly that it has done so.
    """
    want = len(KNOWN.split(","))
    seen = None
    for attempt in range(1, tries + 1):
        ser.write(b"h")
        ser.flush()
        deadline = time.time() + 3.0
        while time.time() < deadline:
            line = ser.readline().decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if line.startswith("F1"):
                return line
            seen = line
        print(f"  asked for the header, none yet ({attempt}/{tries})...")

    if seen and seen.count(",") + 1 == want:
        print("\n  The sketch did not answer 'h', so it predates firmware v2.1.")
        print(f"  Rows carry the expected {want} fields, so using known names:")
        print(f"  {KNOWN}")
        print("  Add printHeader() and the 'h' command to the sketch to fix this.\n")
        return KNOWN
    raise SystemExit(
        "No header, and the rows do not have the expected field count.\n"
        "Check the sketch is running and the baud rate is 115200."
    )


def reader(ser, writer, fh):
    """Background thread: one line in from the Nano = one row out, printed."""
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

        writer.writerow([datetime.now().isoformat(timespec="milliseconds"), lab]
                        + line.split(","))
        fh.flush()

        # The whole point: show the reading as it arrives.
        print(f"[{n:4d}] {lab or '-':<12s} {line}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_name")
    ap.add_argument("--port", default=None)
    args = ap.parse_args()

    port = find_port(args.port)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{datetime.now():%Y-%m-%d_%H%M}_{args.run_name}.csv"

    print(f"Port   : {port}")
    print(f"Writing: {out}\n")

    ser = serial.Serial(port, BAUD, timeout=1)
    # No reset_input_buffer() here: it used to throw away the header line.

    header = wait_for_header(ser)
    print(f"Header : {header}\n")

    fh = out.open("w", newline="")
    writer = csv.writer(fh)
    writer.writerow(["pc_time", "label"] + header.split(","))
    fh.flush()

    t = threading.Thread(target=reader, args=(ser, writer, fh), daemon=True)
    t.start()

    print("Type a label and press Enter. /w /v /d to switch, /n count, /q stop.\n")
    try:
        while not S["stop"]:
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
                    with LOCK:
                        print(f"  [{S['rows']} rows written]", flush=True)
                    continue
                if cmd in COMMANDS:
                    ser.write(cmd.encode())
                    ser.flush()
                    print(f"  -> Nano: {COMMANDS[cmd]}", flush=True)
                    continue
                print(f"  unknown command '/{cmd}'. Use /w /v /d /n /q", flush=True)
                continue

            with LOCK:
                S["label"] = entry
            print(f"  label = {entry}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        S["stop"] = True
        t.join(timeout=2)
        ser.close()
        fh.close()
        print(f"\nStopped. {S['rows']} rows -> {out}")


if __name__ == "__main__":
    main()
