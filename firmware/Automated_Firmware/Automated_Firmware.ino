/*
  spectro_csv_v5_ui.ino
  ---------------------------------------------------------------
  spectro_csv_v4 plus an instrument-style OLED cycle.

  Idle          "To blank: insert water and press B"
  During b/m    "Waiting...", then a live readout of the lit source's
                peak-channel absorbance
  After b/m     screen 1, 2 s : per-source summary
                  after BLANK   blank level, % of full scale
                  after MEASURE absorbance at each source's peak channel
                screen 2, 5 s : 12-channel bar spectrum, white source
                screen 3      : prompt for the next step, stays up

  The peak channel is found per source from the stored blank, so it
  follows the hardware rather than being hard-coded.

  CSV output is byte-for-byte unchanged, so existing analysis still works.

  Board  : Arduino Nano 33 BLE Sense Rev2
  Sensors: AS7343  (I2C 0x39)  transmission at 0 deg
           TSL2591 (I2C 0x29)  scatter at 90 deg
           SSD1306 (I2C 0x3D)  OLED, reset on D5

  Serial commands
  ---------------
      b  run one BLANK sequence
      m  run one MEASURE sequence
      s  stop a running sequence, all LEDs off
      w  white LED, manual, hold
      v  405 nm LED, manual, hold
      r  red LED, manual, hold
      d  all LEDs off, settings unchanged -> dark reading
      h  reprint the CSV header
      P  P<text> then newline: show <text> on the OLED
      g  cycle the TSL2591 gain:        1x -> 25x -> 428x -> 9876x
      t  cycle the TSL2591 integration: 100 -> 200 -> 300 -> 600 ms
      G  step the AS7343 gain of the ACTIVE source

  Licence: MIT
*/

#define USE_TEMP 1

#include <string.h>
#include <Adafruit_AS7343.h>
#include <Adafruit_TSL2591.h>
#include <Adafruit_SSD1306.h>
#define OLED_RST 5
Adafruit_SSD1306 oled(128, 64, &Wire, OLED_RST);
bool oledOK = false;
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
  uint16_t      secs;
};

// MEASURE these on the water blank and freeze them for the whole series.
Source SOURCES[] = {
  { "white", PIN_WHITE, AS7343_GAIN_64X,  99, 599, 8 },
  { "v405",  PIN_V405,  AS7343_GAIN_32X,  99, 599, 8 },
  { "red",   PIN_RED,   AS7343_GAIN_512X, 99, 599, 6 },
};
const int N_SRC = 3;

// channel names; array order 0..11 is increasing wavelength, 12 is broadband
const char* CH_NAME[13] = { "F1","F2","FZ","F3","F4","F5","FY",
                            "FXL","F6","F7","F8","NIR","VIS" };
const int N_SPEC = 12;          // F1..NIR are spectral; VIS is broadband

int  active = 0;
bool ledOff = false;

// ---- sequence state --------------------------------------------------
int           seqMode   = 0;      // 0 manual, 1 blank, 2 measure
int           seqStep   = 0;
unsigned long seqEnd    = 0;
uint32_t      seqNum    = 0;
const char*   phaseName = "idle";

double segSum[13];
long   segN = 0;

double blankCh[N_SRC][13];  bool blankValid[N_SRC] = { false, false, false };
double measCh [N_SRC][13];  bool measValid [N_SRC] = { false, false, false };

// ---- post-sequence display -------------------------------------------
const unsigned long UI_SUM_MS  = 7000;    // per-source summary
const unsigned long UI_SPEC_MS = 7000;    // spectrum
int           uiStep  = 0;      // 0 idle, 1 summary showing, 2 spectrum showing
unsigned long uiUntil = 0;
int           lastMode = 0;     // 1 = blank, 2 = measure

// ---- runtime gain stepping -------------------------------------------
const as7343_gain_t GAINS[] = {
  AS7343_GAIN_16X,  AS7343_GAIN_32X,  AS7343_GAIN_64X,
  AS7343_GAIN_128X, AS7343_GAIN_256X, AS7343_GAIN_512X
};
const float GAIN_X[] = { 16, 32, 64, 128, 256, 512 };
const int   N_GAINS  = 6;
int         gainIdx  = 4;

// ---- board temperature -----------------------------------------------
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

// ---- TSL2591 ---------------------------------------------------------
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
int tslGainIdx = 2;
int tslTimeIdx = 3;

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
long  fsoOf(int s) { return (long)(SOURCES[s].atime + 1) * (SOURCES[s].astep + 1); }

void allLedsOff() {
  digitalWrite(PIN_WHITE, LOW);
  digitalWrite(PIN_V405,  LOW);
  digitalWrite(PIN_RED,   LOW);
}

// ===================== helpers used by the display ====================

// peak channel for a source, taken from its stored blank
int peakChan(int s) {
  if (!blankValid[s]) return 7;                 // FXL as a fallback
  int best = 0; double bv = -1.0;
  for (int i = 0; i < N_SPEC; i++)
    if (blankCh[s][i] > bv) { bv = blankCh[s][i]; best = i; }
  return best;
}

// A = -log10(sample / blank) for the ACTIVE source, live
float absorb(double sample, int ch) {
  if (!blankValid[active]) return NAN;
  double b = blankCh[active][ch];
  if (b <= 1.0 || sample <= 0.0) return NAN;
  return -log10(sample / b);
}

// absorbance of the stored measurement against the stored blank
float absAt(int s, int ch) {
  if (!blankValid[s] || !measValid[s]) return NAN;
  double b = blankCh[s][ch], m = measCh[s][ch];
  if (b <= 1.0 || m <= 0.0) return NAN;
  return -log10(m / b);
}

// ===================== OLED ===========================================
void oledLines(const char* l1, const char* l2 = "", const char* l3 = "") {
  if (!oledOK) return;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 16); oled.print(l1);
  oled.setCursor(0, 30); oled.print(l2);
  oled.setCursor(0, 44); oled.print(l3);
  oled.display();
}

// live readout during a measure sequence: the lit source's peak channel only
void oledPeakLive(int s, double mean[]) {
  if (!oledOK) return;
  static uint32_t last = 0;
  if (millis() - last < 400) return;
  last = millis();
  int ch = peakChan(s);
  float a = absorb(mean[ch], ch);
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);  oled.print("MEASURING  "); oled.print(SOURCES[s].name);
  oled.setCursor(0, 20); oled.print("A at "); oled.print(CH_NAME[ch]);
  oled.setTextSize(3);
  oled.setCursor(0, 36);
  if (isnan(a)) oled.print("--"); else oled.print(a, 3);
  oled.display();
}

// screen 1: one line per source
void drawSummary() {
  if (!oledOK) return;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.print(lastMode == 1 ? "BLANK  level, % FS" : "SAMPLE  A at peak ch");
  for (int s = 0; s < N_SRC; s++) {
    int ch = peakChan(s);
    int y = 18 + 15 * s;
    oled.setCursor(0,  y);  oled.print(SOURCES[s].name);
    oled.setCursor(42, y);  oled.print(CH_NAME[ch]);
    oled.setCursor(76, y);
    if (lastMode == 1) {
      if (!blankValid[s]) { oled.print("--"); }
      else { oled.print(100.0 * blankCh[s][ch] / fsoOf(s), 1); oled.print("%"); }
    } else {
      float a = absAt(s, ch);
      if (isnan(a)) oled.print("--"); else oled.print(a, 3);
    }
  }
  oled.display();
}

// screen 2: 12-channel bar spectrum for the white source
void drawSpectrum() {
  if (!oledOK) return;
  const int S = 0;                              // white
  float v[N_SPEC]; float vmax = 0;
  for (int i = 0; i < N_SPEC; i++) {
    if (lastMode == 1) v[i] = blankValid[S] ? (float)(100.0 * blankCh[S][i] / fsoOf(S)) : 0;
    else               { float a = absAt(S, i); v[i] = (isnan(a) || a < 0) ? 0 : a; }
    if (v[i] > vmax) vmax = v[i];
  }
  if (vmax <= 0) vmax = 1;

  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);
  oled.print(lastMode == 1 ? "white,blank,%FS" : "white,A,spectrum");
  oled.setCursor(92, 0);
  oled.print(vmax, (lastMode == 1 ? 0 : 2));

  const int Y0 = 62, H = 44, W = 9, GAP = 1, X0 = 4;
  for (int i = 0; i < N_SPEC; i++) {
    int h = (int)(H * v[i] / vmax + 0.5f);
    if (h < 1) h = 1;
    oled.fillRect(X0 + i * (W + GAP), Y0 - h, W, h, SSD1306_WHITE);
  }
  oled.drawFastHLine(0, 63, 128, SSD1306_WHITE);
  oled.display();
}

// screen 3: what to do next
void drawPrompt() {
  if (lastMode == 1) oledLines("Blank stored.", "Insert sample,", "then press M");
  else               oledLines("Done.", "Insert water,", "then press B");
}

// ===================== acquisition ====================================
void printHeader() {
  Serial.println("F1,F2,FZ,F3,F4,F5,FY,FXL,F6,F7,F8,NIR,VIS,"
                 "led,gain,atime,astep,"
                 "tsl_full,tsl_ir,tsl_vis,tsl_gain,tsl_ms,"
                 "temp_c,humid_pct,"
                 "phase,seq,a450,a600,a690,"
                 "src");
}

void applySource() {
  allLedsOff();
  Source &s = SOURCES[active];
  as7343.setGain(s.gain);
  as7343.setATIME(s.atime);
  as7343.setASTEP(s.astep);
  if (!ledOff) digitalWrite(s.pin, HIGH);
  delay(SETTLE_MS);
  readTsl();                      // once per source change; 600 ms blocks
  for (int i = 0; i < 13; i++) segSum[i] = 0;
  segN = 0;
}

void storeSeg(double dst[][13], bool valid[]) {
  if (segN == 0) return;
  for (int i = 0; i < 13; i++) dst[active][i] = segSum[i] / segN;
  valid[active] = true;
}

void startSequence(int mode) {
  uiStep    = 0;                                // cancel any pending display
  seqMode   = mode;
  phaseName = (mode == 1) ? "blank" : "meas";
  seqNum++;
  seqStep = 0; active = 0; ledOff = false;
  if (mode == 2) for (int s = 0; s < N_SRC; s++) measValid[s] = false;
  applySource();
  seqEnd = millis() + 1000UL * SOURCES[0].secs;
  Serial.print("# sequence "); Serial.print(seqNum);
  Serial.print(" "); Serial.print(phaseName); Serial.println(" started");
  oledLines("Waiting...", (mode == 1) ? "blanking" : "measuring");
}

void stopSequence(bool marker) {
  int was = seqMode;
  seqMode = 0; ledOff = true; allLedsOff();
  if (marker) {
    // one marker row so the swap point is visible in the CSV
    for (int c = 0; c < 13; c++) Serial.print("0,");
    Serial.print("0,0,0,0,");
    Serial.print("0,0,0,0,0,");
    Serial.print(tempC, 2);    Serial.print(",");
    Serial.print(humidPct, 1); Serial.print(",");
    Serial.print("swap,"); Serial.print(seqNum); Serial.print(",,,");
    Serial.println("swap");
  }
  phaseName = "idle";
  if (marker && was) {                          // start the display cycle
    lastMode = was;
    drawSummary();
    uiStep = 1; uiUntil = millis() + UI_SUM_MS;
  }
}

void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if      (c == 'b') { startSequence(1); }
    else if (c == 'm') { startSequence(2); }
    else if (c == 's') { stopSequence(false); }
    else if (c == 'w') { seqMode=0; phaseName="manual"; active=0; ledOff=false; applySource(); }
    else if (c == 'v') { seqMode=0; phaseName="manual"; active=1; ledOff=false; applySource(); }
    else if (c == 'r') { seqMode=0; phaseName="manual"; active=2; ledOff=false; applySource(); }
    else if (c == 'd') { seqMode=0; phaseName="manual"; ledOff=true;  applySource(); }
    else if (c == 'h') { printHeader(); }
    else if (c == 'P') {
      char buf[40];
      int n = Serial.readBytesUntil('\n', buf, 39);
      buf[n] = 0;
      uiStep = 0;
      oledLines(buf);
    }
    else if (c == 'g') { tslGainIdx = (tslGainIdx+1)%4; applyTsl(); readTsl(); }
    else if (c == 't') { tslTimeIdx = (tslTimeIdx+1)%4; applyTsl(); readTsl(); }
    else if (c == 'G') {
      gainIdx = (gainIdx+1)%N_GAINS;
      SOURCES[active].gain = GAINS[gainIdx];
      applySource();
      Serial.print("# AS7343 gain now "); Serial.print(GAIN_X[gainIdx], 0);
      Serial.print("x on source "); Serial.println(SOURCES[active].name);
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
  Serial.println(tslOK ? "# TSL2591 found at 0x29" : "# TSL2591 NOT found - logging zeros");
  applyTsl();

  for (int i = 0; i < N_GAINS; i++)
    if (GAINS[i] == SOURCES[active].gain) gainIdx = i;

  ledOff = true;              // start dark; nothing lights until asked
  applySource();
  oledOK = oled.begin(SSD1306_SWITCHCAPVCC, 0x3D);
  Serial.println(oledOK ? "# OLED found at 0x3D" : "# OLED NOT found");
  oledLines("To blank:", "insert water,", "and press B");
  printHeader();
  Serial.println("# ready.  b = blank,  m = measure,  s = stop");
}

void loop() {
  handleSerial();
  updateTemp();

  // ---- post-sequence display cycle, non-blocking ----
  if (uiStep && (long)(millis() - uiUntil) >= 0) {
    if (uiStep == 1)      { drawSpectrum(); uiStep = 2; uiUntil = millis() + UI_SPEC_MS; }
    else if (uiStep == 2) { drawPrompt();   uiStep = 0; }
  }

  // ---- advance the sequence if a segment has expired ----
  if (seqMode && (long)(millis() - seqEnd) >= 0) {
    if      (seqMode == 1) storeSeg(blankCh, blankValid);
    else if (seqMode == 2) storeSeg(measCh,  measValid);
    seqStep++;
    if (seqStep >= N_SRC) {
      stopSequence(true);
      Serial.println("# sequence done - change the cuvette, then b or m");
    } else {
      active = seqStep; ledOff = false; applySource();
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
    oledPeakLive(active, mean);
  } else {
    Serial.print(",,");                   Serial.print(",");
  }

  if (ledOff) Serial.print("dark_");
  Serial.println(s.name);                     // src stays LAST

  delay(200);
}