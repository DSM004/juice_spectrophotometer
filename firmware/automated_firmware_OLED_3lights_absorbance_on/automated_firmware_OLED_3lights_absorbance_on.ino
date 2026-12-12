/*
  spectro_csv_v4.ino
  ---------------------------------------------------------------
  Three-LED juice spectrophotometer.
  Board  : Arduino Nano 33 BLE Sense Rev2
  Sensors: AS7343  (I2C 0x39)  transmission at 0 deg
           TSL2591 (I2C 0x29)  scatter at 90 deg  -- OPTIONAL

  Changes from v3b
  ----------------
  A. Third source: red LED on D4. allLedsOff() covers all three, so the
     dark command really is dark.
  B. Timed sequence: white 8 s -> 405 nm 4 s -> red 4 s -> swap marker.
     'b' runs it as a BLANK, 'm' runs it as a MEASUREMENT.
  C. A blank sequence stores the mean counts per source. A measurement
     sequence then prints live absorbance in three new columns,
     a450 / a600 / a690, computed against that stored blank.
         A = -log10( (I_sample - I_dark) / (I_blank - I_dark) )
     This is a bench readout for spotting a bad fill while you are still
     standing at the instrument. The REPORTED absorbances still come
     from the Python side, which interpolates the blank in time between
     the bracketing blank groups; the firmware cannot do that because it
     does not know the future.
  D. TSL2591 frozen at index 3 on both axes: 9876x and 600 ms. 'g' and
     't' still work if you need them, but they no longer start anywhere
     else. A 600 ms integration blocks, so the TSL is read ONCE per
     segment rather than once per row.
  E. AS7343 gains: white 256x / ATIME 99, 405 nm 64x / ATIME 29,
     red 512x / ATIME 99 (tuned 4 Dec, 36 % of full scale).
  G. OLED on I2C 0x3D with reset on D5. It prompts through the run, shows
     LIVE A450 / A600 / A690 while a measure sequence is running, and the
     'P' command puts the analysis verdict on the screen afterwards.
  F. New columns phase, seq, a450, a600, a690 sit before 'src', which
     stays LAST so the existing analysis keeps working.

  Serial commands (single characters)
  -----------------------------------
      P  P<text> then newline: show <text> on the OLED
      b  run one BLANK sequence      white 8 s, 405 nm 4 s, red 4 s
      m  run one MEASURE sequence    same timings
      s  stop a running sequence, all LEDs off
      w  white LED, manual, hold
      v  405 nm LED, manual, hold
      r  red LED, manual, hold
      d  all LEDs off, settings unchanged  -> dark reading
      h  reprint the CSV header
      g  cycle the TSL2591 gain: 1x -> 25x -> 428x -> 9876x -> 1x
      t  cycle the TSL2591 integration: 100 -> 200 -> 300 -> 600 ms
      G  step the AS7343 gain of the ACTIVE source:
         16x -> 32x -> 64x -> 128x -> 256x -> 512x -> 16x

  Licence: MIT
*/

#define USE_TEMP 1      // set to 0 if Arduino_HS300x is not installed

#include <string.h>
#include <Adafruit_AS7343.h>
#include <Adafruit_TSL2591.h>
#include <Adafruit_SSD1306.h>
#define OLED_RST 5
Adafruit_SSD1306 oled(128, 64, &Wire, OLED_RST);
bool oledOK = false;

void oledMsg(const char* l1, const char* l2 = "") {
  if (!oledOK) return;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 20); oled.print(l1);
  oled.setCursor(0, 36); oled.print(l2);
  oled.display();
}

// Live absorbance on the OLED during a measure sequence. Rate-limited:
// an I2C screen update costs a few ms and the row loop is only ~200 ms.
void oledAbs(const char* src, float a450, float a600, float a690) {
  if (!oledOK) return;
  static uint32_t last = 0;
  if (millis() - last < 400) return;
  last = millis();
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);  oled.print("MEASURING  "); oled.print(src);
  oled.setTextSize(2);
  oled.setCursor(0, 16); oled.print("A450 ");
  if (isnan(a450)) oled.print("--"); else oled.print(a450, 3);
  oled.setTextSize(1);
  oled.setCursor(0, 40); oled.print("A600 ");
  if (isnan(a600)) oled.print("--"); else oled.print(a600, 3);
  oled.setCursor(0, 52); oled.print("A690 ");
  if (isnan(a690)) oled.print("--"); else oled.print(a690, 3);
  oled.display();
}
#if USE_TEMP
  #include <Arduino_HS300x.h>
#endif

Adafruit_AS7343  as7343;
Adafruit_TSL2591 tsl = Adafruit_TSL2591(2591);

const int PIN_WHITE = 2;
const int PIN_V405  = 3;
const int PIN_RED   = 4;

struct Source {
  const char*   name;
  int           pin;
  as7343_gain_t gain;
  uint8_t       atime;
  uint16_t      astep;
  uint16_t      secs;     // how long this source runs inside a sequence
};

// MEASURE these on the water blank and freeze them for the whole series.
Source SOURCES[] = {
  { "white", PIN_WHITE, AS7343_GAIN_64X, 99, 599, 8 },
  { "v405",  PIN_V405,  AS7343_GAIN_32X,  99, 599, 8 },
  { "red",   PIN_RED,   AS7343_GAIN_512X, 99, 599, 6 },   // tuned 4 Dec: 36 % FS
};
const int N_SRC = 3;

int  active = 0;
bool ledOff = false;

// ---- sequence state -------------------------------------------------
// mode 0 = manual (v3b behaviour), 1 = blank sequence, 2 = measure
int           seqMode   = 0;
int           seqStep   = 0;      // which source we are on
unsigned long seqEnd    = 0;      // millis() when this segment ends
uint32_t      seqNum    = 0;      // increments on every b or m
const char*   phaseName = "idle";

// per-segment accumulator, used to store a blank
double segSum[13];
long   segN = 0;

// ---- stored blank, per source --------------------------------------
double blankCh[N_SRC][13];
bool   blankValid[N_SRC] = { false, false, false };

// ---- C3: runtime gain stepping -------------------------------------
const as7343_gain_t GAINS[] = {
  AS7343_GAIN_16X,  AS7343_GAIN_32X,  AS7343_GAIN_64X,
  AS7343_GAIN_128X, AS7343_GAIN_256X, AS7343_GAIN_512X
};
const float GAIN_X[] = { 16, 32, 64, 128, 256, 512 };
const int   N_GAINS  = 6;
int         gainIdx  = 4;

// ---- C5: board temperature -----------------------------------------
float tempC = -999.0f, humidPct = -999.0f;
bool  tempOK = false;

void updateTemp() {
#if USE_TEMP
  if (!tempOK) return;
  float t = HS300x.readTemperature();
  float h = HS300x.readHumidity();
  if (t > -40 && t < 125) { tempC = t; humidPct = h; }
#endif
}

const int N_AVERAGE = 10;
const int SETTLE_MS = 300;

// ---- TSL2591 state -------------------------------------------------
// FROZEN at index 3 on both axes: 9876x and 600 ms, the values tuned on
// 2 Dec. 'g' and 't' still cycle them if you need to go back.
bool tslOK = false;
const tsl2591Gain_t TSL_GAINS[] = {
  TSL2591_GAIN_LOW, TSL2591_GAIN_MED, TSL2591_GAIN_HIGH, TSL2591_GAIN_MAX
};
const float TSL_GAIN_X[] = { 1.0f, 25.0f, 428.0f, 9876.0f };
const tsl2591IntegrationTime_t TSL_TIMES[] = {
  TSL2591_INTEGRATIONTIME_100MS, TSL2591_INTEGRATIONTIME_200MS,
  TSL2591_INTEGRATIONTIME_300MS, TSL2591_INTEGRATIONTIME_600MS
};
const uint16_t TSL_TIME_MS[] = { 100, 200, 300, 600 };
int tslGainIdx = 2;      // 9876x   <-- FROZEN
int tslTimeIdx = 3;      // 600 ms  <-- FROZEN

// one TSL read per segment, because 600 ms blocks
uint16_t tFull = 0, tIR = 0, tVis = 0;

void applyTsl() {
  if (!tslOK) return;
  tsl.setGain(TSL_GAINS[tslGainIdx]);
  tsl.setTiming(TSL_TIMES[tslTimeIdx]);
}

void readTsl() {
  if (!tslOK) { tFull = tIR = tVis = 0; return; }
  uint32_t lum = tsl.getFullLuminosity();
  tIR   = lum >> 16;
  tFull = lum & 0xFFFF;
  tVis  = (tFull > tIR) ? (tFull - tIR) : 0;
}

float gainValue(as7343_gain_t g) { return 0.5f * (1 << (int)g); }

void allLedsOff() {
  digitalWrite(PIN_WHITE, LOW);
  digitalWrite(PIN_V405,  LOW);
  digitalWrite(PIN_RED,   LOW);
}

void applySource() {
  allLedsOff();
  Source &s = SOURCES[active];
  as7343.setGain(s.gain);
  as7343.setATIME(s.atime);
  as7343.setASTEP(s.astep);
  if (!ledOff) digitalWrite(s.pin, HIGH);
  delay(SETTLE_MS);
  readTsl();                      // once per source change
  for (int i = 0; i < 13; i++) segSum[i] = 0;
  segN = 0;
}

void printHeader() {
  Serial.println("F1,F2,FZ,F3,F4,F5,FY,FXL,F6,F7,F8,NIR,VIS,"
                 "led,gain,atime,astep,"
                 "tsl_full,tsl_ir,tsl_vis,tsl_gain,tsl_ms,"
                 "temp_c,humid_pct,"
                 "phase,seq,a450,a600,a690,"
                 "src");
}

// store the segment mean as this source's blank
void storeBlank() {
  if (segN == 0) return;
  for (int i = 0; i < 13; i++) blankCh[active][i] = segSum[i] / segN;
  blankValid[active] = true;
}

// A = -log10(sample / blank). Dark is not subtracted here: it is below
// 1.1 counts at 512x against a blank of ~33000, i.e. under 1.5e-5 AU.
// The Python side does subtract it.
float absorb(double sample, int ch) {
  if (!blankValid[active]) return NAN;
  double b = blankCh[active][ch];
  if (b <= 1.0 || sample <= 0.0) return NAN;
  return -log10(sample / b);
}

void startSequence(int mode) {
  seqMode   = mode;
  phaseName = (mode == 1) ? "blank" : "meas";
  seqNum++;
  seqStep   = 0;
  active    = 0;
  ledOff    = false;
  applySource();
  seqEnd = millis() + 1000UL * SOURCES[0].secs;
  Serial.print("# sequence "); Serial.print(seqNum);
  Serial.print(" "); Serial.print(phaseName);
  Serial.println(" started: white 8s -> 405nm 4s -> red 4s");
  oledMsg("Waiting...", (mode == 1) ? "blanking" : "measuring");
}

void stopSequence(bool marker) {
  int seqMode_was = seqMode;
  seqMode = 0;
  ledOff  = true;
  allLedsOff();
  if (marker) {
    // one marker row so the swap point is visible in the CSV
    for (int c = 0; c < 13; c++) Serial.print("0,");
    Serial.print("0,0,0,0,");
    Serial.print("0,0,0,0,0,");
    Serial.print(tempC, 2); Serial.print(",");
    Serial.print(humidPct, 1); Serial.print(",");
    Serial.print("swap,"); Serial.print(seqNum); Serial.print(",,,");
    Serial.println("swap");
  }
  phaseName = "idle";
  if (marker) {
    if (seqMode_was == 1) oledMsg("Input cuvette.", "Type /m.");
    else                  oledMsg("To Blank, type /b");
  }
}

void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if      (c == 'b') { startSequence(1); }
    else if (c == 'm') { startSequence(2); }
    else if (c == 's') { stopSequence(false); }
    else if (c == 'w') { seqMode = 0; phaseName = "manual"; active = 0; ledOff = false; applySource(); }
    else if (c == 'v') { seqMode = 0; phaseName = "manual"; active = 1; ledOff = false; applySource(); }
    else if (c == 'r') { seqMode = 0; phaseName = "manual"; active = 2; ledOff = false; applySource(); }
    else if (c == 'd') { seqMode = 0; phaseName = "manual"; ledOff = true;  applySource(); }
    else if (c == 'h') { printHeader(); }
    // P<text>\n  -> write one line to the OLED. autorun_v6.py uses this
    // to put the verdict on the screen when the analysis finishes.
    else if (c == 'P') {
      char buf[40];
      int n = Serial.readBytesUntil('\n', buf, 39);
      buf[n] = 0;
      oledMsg(buf);
    }
    else if (c == 'g') { tslGainIdx = (tslGainIdx + 1) % 4; applyTsl(); readTsl(); }
    else if (c == 't') { tslTimeIdx = (tslTimeIdx + 1) % 4; applyTsl(); readTsl(); }
    else if (c == 'G') {
      gainIdx = (gainIdx + 1) % N_GAINS;
      SOURCES[active].gain = GAINS[gainIdx];
      applySource();
      Serial.print("# AS7343 gain now ");
      Serial.print(GAIN_X[gainIdx], 0);
      Serial.print("x on source ");
      Serial.println(SOURCES[active].name);
    }
  }
}

void panicBlink() {
  pinMode(LED_BUILTIN, OUTPUT);
  while (1) {
    digitalWrite(LED_BUILTIN, HIGH); delay(150);
    digitalWrite(LED_BUILTIN, LOW);  delay(150);
  }
}

void setup() {
  pinMode(PIN_WHITE, OUTPUT);
  pinMode(PIN_V405,  OUTPUT);
  pinMode(PIN_RED,   OUTPUT);
  allLedsOff();

  Serial.begin(115200);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);

  if (!as7343.begin()) {
    Serial.println("# AS7343 not found - check SDA/SCL/3V3/GND");
    panicBlink();
  }

#if USE_TEMP
  tempOK = HS300x.begin();
  Serial.println(tempOK ? "# HS300x found" : "# HS300x NOT found");
  updateTemp();
#endif

  tslOK = tsl.begin();
  Serial.println(tslOK ? "# TSL2591 found at 0x29 - FROZEN at 9876x / 600 ms"
                       : "# TSL2591 NOT found - logging zeros");
  applyTsl();

  for (int i = 0; i < N_GAINS; i++)
    if (GAINS[i] == SOURCES[active].gain) gainIdx = i;

  ledOff = true;              // start dark; nothing lights until asked
  applySource();
  oledOK = oled.begin(SSD1306_SWITCHCAPVCC, 0x3D);
  Serial.println(oledOK ? "# OLED found at 0x3D" : "# OLED NOT found");
  oledMsg("To Blank, type /b");
  printHeader();
  Serial.println("# ready.  b = blank sequence,  m = measure sequence,  s = stop");
}

void loop() {
  handleSerial();
  updateTemp();

  // ---- advance the sequence if a segment has expired ----
  if (seqMode && (long)(millis() - seqEnd) >= 0) {
    if (seqMode == 1) storeBlank();        // this segment was a blank
    seqStep++;
    if (seqStep >= N_SRC) {
      stopSequence(true);                  // prints the swap marker
      Serial.println("# sequence done - change the cuvette, then b or m");
    } else {
      active = seqStep;
      ledOff = false;
      applySource();
      seqEnd = millis() + 1000UL * SOURCES[active].secs;
    }
  }

  if (seqMode == 0 && strcmp(phaseName, "idle") == 0) { delay(100); return; }

  // ---------------- AS7343: average N_AVERAGE reads ----------------
  uint16_t r[18];
  uint32_t sum[13] = {0};
  int good = 0;

  for (int i = 0; i < N_AVERAGE; i++) {
    if (!as7343.readAllChannels(r)) { delay(20); continue; }
    sum[0]  += r[AS7343_CHANNEL_F1];
    sum[1]  += r[AS7343_CHANNEL_F2];
    sum[2]  += r[AS7343_CHANNEL_FZ];
    sum[3]  += r[AS7343_CHANNEL_F3];
    sum[4]  += r[AS7343_CHANNEL_F4];
    sum[5]  += r[AS7343_CHANNEL_F5];
    sum[6]  += r[AS7343_CHANNEL_FY];
    sum[7]  += r[AS7343_CHANNEL_FXL];
    sum[8]  += r[AS7343_CHANNEL_F6];
    sum[9]  += r[AS7343_CHANNEL_F7];
    sum[10] += r[AS7343_CHANNEL_F8];
    sum[11] += r[AS7343_CHANNEL_NIR];
    sum[12] += r[AS7343_CHANNEL_VIS_TL_0];
    good++;
  }
  if (good == 0) { Serial.println("read failed"); delay(500); return; }

  double mean[13];
  for (int c = 0; c < 13; c++) {
    mean[c] = (double)sum[c] / good;
    segSum[c] += mean[c];
  }
  segN++;

  // ---------------- one CSV row ----------------
  Source &s = SOURCES[active];
  for (int c = 0; c < 13; c++) { Serial.print(mean[c], 1); Serial.print(","); }
  Serial.print(ledOff ? 0 : 1);               Serial.print(",");
  Serial.print(gainValue(s.gain), 1);         Serial.print(",");
  Serial.print(s.atime);                      Serial.print(",");
  Serial.print(s.astep);                      Serial.print(",");

  Serial.print(tFull);                        Serial.print(",");
  Serial.print(tIR);                          Serial.print(",");
  Serial.print(tVis);                         Serial.print(",");
  Serial.print(TSL_GAIN_X[tslGainIdx], 0);    Serial.print(",");
  Serial.print(TSL_TIME_MS[tslTimeIdx]);      Serial.print(",");

  Serial.print(tempC, 2);                     Serial.print(",");
  Serial.print(humidPct, 1);                  Serial.print(",");

  Serial.print(phaseName);                    Serial.print(",");
  Serial.print(seqNum);                       Serial.print(",");

  // live absorbance, only meaningful once a blank has been taken
  if (seqMode == 2 && blankValid[active]) {
    float a450 = absorb(mean[2], 2);      // FZ  450
    float a600 = absorb(mean[7], 7);      // FXL 600
    float a690 = absorb(mean[9], 9);      // F7  690
    Serial.print(a450, 4); Serial.print(",");
    Serial.print(a600, 4); Serial.print(",");
    Serial.print(a690, 4); Serial.print(",");
    oledAbs(SOURCES[active].name, a450, a600, a690);
  } else {
    Serial.print(",,");                   Serial.print(",");
  }

  if (ledOff) Serial.print("dark_");
  Serial.println(s.name);                     // src stays LAST

  delay(200);
}