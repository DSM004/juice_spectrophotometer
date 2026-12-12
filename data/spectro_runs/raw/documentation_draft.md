# Appendix A — Documentation

> **How to use this draft.** Everything in `[SQUARE BRACKETS]` is a gap only
> you can fill: prices, pin numbers, photographs, measured currents. Everything
> else is written. Appendices do not count against the 2000-word limit, so
> write fully here and keep the body lean.

---

## Budget: what goes in §3 and what goes here

They are not the same content and you should not repeat yourself.

**§3 Design and justification — decisions only, 2–3 sentences.**
State the total against £75, then the one or two choices that cost actually
shaped, then point here. For example:

> The device costs £[XX.XX] against a £75 budget. Cost drove two choices: a
> multispectral filter array (£[XX]) rather than a grating and camera, which
> could not be assembled within budget alongside illumination and a second
> detector; and 2N3904 transistors rather than logic-level MOSFETs, because
> the former were held in department stores at no cost — a decision whose
> measured consequence is quantified in §[sec:drive]. The microcontroller and
> cuvettes were supplied and are excluded. Full bill of materials in
> Appendix A.1.

**Appendix A.1 — the itemised list.** Every part, part number, supplier,
quantity, unit price, line total, grand total. No justification; that lives
in §3. One explains *why*, the other lists *what*.

---

## A.1 Bill of materials and tools

| Item | Part number | Supplier | Qty | Unit (£) | Total (£) |
|---|---|---|---|---|---|
| Multispectral sensor breakout, AS7343 | [PIM####] | Pimoroni / The Pi Hut | 1 | [ ] | [ ] |
| Light sensor breakout, TSL2591 | ADA1980 | The Pi Hut | 1 | [ ] | [ ] |
| White LED, Nichia | NSPL515DS | RS 713-4006 | 1 | [ ] | [ ] |
| 405 nm LED, Bivar InGaN | UV5TZ-405-15 | RS 713-5052 | 1 | [ ] | [ ] |
| Third-bore LED [CONFIRM 850 nm or 640 nm] | 15400385A3590 | Farnell 2764987 | 1 | [ ] | [ ] |
| OLED display, 128×64 I²C | WAV-24102 | The Pi Hut | 1 | [ ] | [ ] |
| 2N3904 NPN transistors | — | Dept. stores | 3 | [ ] | [ ] |
| Resistors, ballast and base | — | Dept. stores | 6 | [ ] | [ ] |
| Breadboard and jumper wire | — | Dept. stores | 1 | [ ] | [ ] |
| M2.5 and M3 screws, nuts, heat-set inserts | — | Makerspace | — | [ ] | [ ] |
| Black PLA filament, [XX] g | — | Makerspace | — | [ ] | [ ] |
| **Total** | | | | | **[ ]** |

**Supplied, excluded from the budget:** Arduino Nano 33 BLE Sense Rev2;
Kartell 1961 PMMA cuvettes, 12 × 12 × 45 mm, 10 mm path.

All parts are available from University-approved suppliers with stated part
numbers, so the device can be reordered without substitution.

**Tools required**

| Tool | Used for |
|---|---|
| FDM 3D printer, 0.2 mm nozzle | optical block, chassis, lid |
| Soldering iron + solder | Nano headers, LED leads |
| Soldering iron with insert tip (or spare tip) | M2.5 / M3 heat-set inserts |
| Digital multimeter | LED currents, continuity, pull-up values |
| Digital calipers | cuvette and board dimensions before printing |
| Small cross-head driver, M2.5 and M3 | sensor and lid fixings |
| Adjustable pipette, 0.1–3 mL + tips | dilution series |
| Lint-free tissue | cuvette faces |

Print time approximately [XX] h; assembly approximately 2 h.

---

## A.2 Assembly instructions

> Photograph each numbered step as you reassemble. A photo per step is what
> the brief asks for.

**1. Print the parts.** `hardware/optical_block_v7.scad` (part = "body"),
`chassis_v3.scad` (parts "base", "lid", "plug"). PLA or PETG, black, 0.2 mm
layers, 3 perimeters, 15 % infill. No supports: every part is modelled in its
print orientation. `[PHOTO: the three printed parts]`

**2. Fit the heat-set inserts.** Four M3 in the chassis base for the optical
block, four M3 in the base corners for the lid, four M2.5 in the lid for the
OLED. Press in with a hot iron until flush. `[PHOTO]`

**3. Seat the AS7343.** Into the +X face of the optical block, sensor window
facing the cuvette well. Two M2.5 screws with nuts from the outside. The
screws matter: before they were fitted, channel counts varied by up to a
factor of three between otherwise identical runs. `[PHOTO]`

**4. Seat the TSL2591.** Into the +Y face at 90° to the beam, four M2.5
screws. `[PHOTO]`

**5. Fit the LEDs.** Push each into its bore until the body bottoms out:
white in the lower bore (−6°), 405 nm in the middle (+6°), the third source
in the upper bore (+18°). **Secure each with adhesive putty around the
flange.** Friction fit alone allows the LEDs to move between sessions, which
was the dominant uncertainty before this change (§[sec:optomech]).
`[PHOTO showing the three bores]`

**6. Leave the pinhole plate out.** The plate slot is empty in the working
configuration. Fitting the field stop drops counts to ≈20 % of full scale
because the bores do not converge at the aperture plane; see
§[sec:limitations]. `[PHOTO of the empty slot]`

**7. Build the driver circuit** on the breadboard per A.3. `[PHOTO]`

**8. Mount everything in the chassis.** Breadboard into the locating rib on
the right, optical block bolted to its four M3 posts on the left, OLED
screwed to the lid with four M2.5. Route the OLED leads with ~150 mm of
slack so the lid can be lifted off. `[PHOTO]`

**9. Close the lid** with four M3 screws. Check the cuvette passes freely
through the lid aperture and into the block's slot. `[PHOTO]`

**10. Mark one cuvette face** with a permanent marker. Always present that
face to the beam: rotating the cuvette between faces changes the blank by
10.9 %, reduced to 0.69 % by this one step. `[PHOTO]`

---

## A.3 Wiring

`[FIGURE: breadboard diagram — you have these already]`

**Pin assignments** `[CONFIRM EVERY ROW AGAINST YOUR BOARD]`

| Signal | Nano pin | Notes |
|---|---|---|
| I²C SDA | A4 | shared bus |
| I²C SCL | A5 | shared bus |
| White LED gate | D[2] | → 2N3904 base via [XXX] Ω |
| 405 nm LED gate | D[3] | → 2N3904 base via [XXX] Ω |
| Third-bore LED gate | D[5] | → 2N3904 base via [XXX] Ω |
| OLED reset | D[?] | if your module has a RST pin |
| 3.3 V | 3V3 | sensors and LED anodes |
| Ground | GND | common; bridge both breadboard rails |

**I²C addresses:** AS7343 `0x39`, TSL2591 `0x29`, OLED `0x3D`.
Note the OLED is **0x3D**, not the more common 0x3C.

**LED driver, one channel per source.** Each LED is switched low-side: the
anode goes to 3.3 V through a ballast resistor, the cathode to the collector
of a 2N3904, the emitter to ground, and the base to a Nano pin through a base
resistor. No microcontroller pin carries LED current, and because a BJT is
current-driven, an undriven pin during reset leaves the channel off.

| Channel | Ballast (Ω) | Base (Ω) | V across ballast | Current (mA) |
|---|---|---|---|---|
| White | [ ] | [ ] | [ ] | [ ] |
| 405 nm | [ ] | [ ] | [ ] | [ ] |
| Third bore | [ ] | [ ] | [ ] | [ ] |

> Measure the voltage across each ballast with the LED lit and divide by the
> resistance. Five minutes with a multimeter fills this table.

**Pull-ups:** all three I²C devices carry their own on-board pull-ups. In
parallel these sum as 1/R_total = Σ1/Rᵢ; with three [10] kΩ sets the bus sees
[3.3] kΩ, comfortably above the ~1.5 kΩ floor at 3.3 V.

---

## A.4 Firmware and software setup

**Arduino side**

1. Install the Arduino IDE and the **Arduino Mbed OS Nano Boards** core.
2. Install libraries: `Adafruit AS7343`, `Adafruit TSL2591`, `Adafruit SSD1306`,
   `Adafruit GFX`, `Adafruit BusIO`.
3. Open `firmware/spectro_csv_v4_full.ino`, select **Arduino Nano 33 BLE Sense
   Rev2** and the correct port, and upload.
4. Open the Serial Monitor at 115200 baud. A working board prints a header
   line beginning:

   ```
   pc_time,label,F1,F2,FZ,F3,F4,F5,FY,FXL,F6,F7,F8,NIR,VIS,led,gain,atime,...
   ```

   If you see nothing, check the baud rate before anything else.

**Host side**

```bash
python3 -m pip install pyserial pandas numpy scipy matplotlib
cd analysis
python3 autorun_v6.py --port /dev/cu.usbserial-XXXX
```

At the prompt: a sample name measures it, `b` takes a blank, Enter finishes.
Raw CSVs are written to `data/raw/` named by timestamp.

**Operating points, frozen for all reported series**

| Source | Detector | Gain | ATIME | ASTEP | Blank level |
|---|---|---|---|---|---|
| White | AS7343 | 64× | 99 | 599 | 26,821 (44.7 % FS) |
| 405 nm | AS7343 | 32× | 99 | 599 | 34,300 (57 % FS) |
| Third bore | AS7343 | 256× | 99 | 599 | 7,900 (13 % FS) |
| — | TSL2591 | 428× | 600 ms | — | ~300 |

---

## A.5 Calibration procedure

1. **Warm up for nine minutes** with the white LED lit. Output rises 7.45 %
   over this period and then settles to −0.0017 %/min.
2. **Prepare dilutions independently from one stock**, not serially. Each
   dilution is pipetted fresh from neat juice and water to a 3 mL total.
   Independent preparation reduced the smallest resolvable concentration
   difference from 35 % to 0.5 % for apple juice.
   *Weigh rather than pipette if you have a balance — between-run
   reproducibility is limited to ~35 % by preparation (§[sec:repro]).*
3. **Use one cuvette throughout**, with its marked face to the beam. Rinse
   three times with the next dilution before filling.
4. **Take a blank first**, then alternate sample, blank, sample, blank. The
   analysis interpolates the blank in time between the two that bracket each
   sample, which removes drift between blank and sample.
5. **Fill to at least 25 mm** of liquid. Below this the upper bore's beam
   passes above the meniscus: two spilled cuvettes in this work read 73 % and
   82 % below trend.
6. **Fit the model:**
   ```bash
   python3 <run>_analysis.py <run>.csv
   ```
   This writes the fits, the residual plots and the per-fill table.
7. **Check the residual plot before trusting the fit.** Curvature means the
   model is wrong; a funnel means weighted least squares is needed.

---

## A.6 Operating instructions (non-technical user)

**What it does.** Measures how much light a juice sample absorbs, and from
that reports which juice it is and how concentrated it is.

**You will need:** the instrument, a USB cable, a computer, the cuvette,
and distilled water.

1. Plug the USB cable into the instrument and the computer.
2. Wait **nine minutes**. The screen shows a countdown. The reading is not
   reliable before this.
3. On the computer, open a terminal and run the command in A.4. Wait for the
   `>` prompt.
4. **Take a blank.** Fill the cuvette with distilled water to the line, wipe
   the outside with tissue, drop it into the slot in the lid with the marked
   face toward you. Type `b` and press Enter. Wait for the screen to finish.
5. **Measure the sample.** Take the cuvette out, empty it, rinse three times
   with the juice, fill to the line, wipe, and put it back the same way
   round. Type a name for the sample and press Enter.
6. **Read the result** on the screen: the juice and its concentration.
7. Repeat from step 4 for each new sample. Take a fresh blank every few
   samples.
8. When finished, press Enter at an empty prompt. The results are saved
   automatically.

**Safety.** Fill and empty the cuvette away from the instrument. The
electronics sit in a separate bay, but liquid inside the case should be
mopped up and the case left open to dry before use. Do not run the
instrument with liquid visible in the base.

---

## A.7 Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| An LED stays lit during the dark reading | Cathode wired straight to ground, bypassing the transistor | Route the cathode to the transistor collector; emitter to ground |
| An LED never lights | Collector wired to ground, or the two breadboard ground rails not bridged | Check the transistor orientation and bridge the rails |
| White LED very dim or dark on 3.3 V | Insufficient headroom: V_f ≈ 3.05 V plus V_CE(sat) ≈ 0.2 V leaves ~0.05 V across the ballast | Reduce the ballast resistance; a smaller value restored usable output |
| Nothing on the OLED | Wrong I²C address | Use **0x3D**, not 0x3C |
| I²C scan finds no devices | Bus pulled too low by parallel pull-ups, or SDA/SCL swapped | Check total pull-up stays above ~1.5 kΩ; confirm A4 = SDA, A5 = SCL |
| Blank reads 59,991 and will not change | Channel saturated | Lower the gain. The white blank at 128× saturated in 81 % of readings |
| Scatter channel pinned at 65,535 | TSL gain too high | Reduce from 9876×; 428× is the working value |
| Sample reads *brighter* than the blank | Forward scatter entering an unstopped aperture | Expected on the third bore; do not treat that channel as absorbance |
| Counts vary ~3× between identical runs | Sensor breakout loose in its seat | Fit the M2.5 screws |
| Readings drift between sessions | LEDs moving in their bores | Secure with adhesive putty |
| `TIMEOUT: no swap marker` | Cycler sketch running while the logger expects prompted mode | Upload `spectro_csv_v4_full.ino`, not the cycler |
| `ModuleNotFoundError: features` | Support files not beside the logger | Keep all scripts in `analysis/` |
| Absorbance negative or wildly high | Blank taken at a different gain from the sample | Blank and sample must share gain; retake the blank |

---

## A.8 Worked example

One raw reading carried by hand from counts to a concentration with its
confidence interval. Source: blackcurrant at 50 % v/v, white LED, 515 nm
channel (F4), from `2026-12-08_1749_C7_Calibration_1_rerun_tuned_gain.csv`.

**1. Raw counts.** Two reads of the sample: 4928.3 and 4980.9, mean
**I_s = 4954.6**, at t = 1641.4 s into the run.

**2. Dark.** Mean of 35 dark readings on the white source: **I_d = 0.55**.

**3. Interpolate the blank.** The bracketing blanks are 12,425.9 at
t = 1308.9 s and 12,332.6 at t = 1918.5 s.

    w     = (1641.4 − 1308.9) / (1918.5 − 1308.9) = 0.5454
    I_b(t)= 12425.9 + (12332.6 − 12425.9) × 0.5454 = 12375.0

**4. Transmittance.**

    T = (I_s − I_d)/(I_b − I_d) = (4954.6 − 0.55)/(12375.0 − 0.55) = 0.40034

**5. Absorbance.**

    A = −log₁₀(0.40034) = 0.3976

**6. Invert the calibration.** The blackcurrant 515 nm fit over ten points
gives b₁ = 0.8598 AU per unit c, b₀ = −0.0289, s_y|x = 0.0186.

    ĉ = (A − b₀)/b₁ = (0.3976 + 0.0289)/0.8598 = 0.4961

**7. Uncertainty on the prediction.**

    s_ĉ = (s_y|x/b₁)·√(1/m + 1/n + (A − Ā)²/(b₁²·S_xx)) = 0.0227
    95 % interval = ĉ ± t₈,₀.₉₇₅ · s_ĉ = 0.4961 ± 0.0523

**Result: 49.6 ± 5.2 % v/v, against a true value of 50 % v/v.**

---

## A.9 Licensing

| Component | Licence |
|---|---|
| Hardware designs (SCAD, STL, schematics) | CERN-OHL-S v2 |
| Firmware and analysis code | MIT |
| Documentation and data | CC BY 4.0 |

Repository, with commit timestamps:
`https://github.com/DSM004/juice_spectrophotometer`

---

## A.10 Replication test

`[Have someone build or operate it from this document alone, then record:]`

Rebuilt / operated from this documentation by `[name]` on `[date]`.

- Steps that required interpretation: `[list]`
- Information found to be missing: `[list]`
- Changes made to this document as a result: `[list]`

Known to be incomplete: `[e.g. LED currents unmeasured at time of writing]`
