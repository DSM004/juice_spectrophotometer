/*
  spectro_cycle_v5.ino
  ---------------------------------------------------------------
  FREE-RUNNING version for re-running C1-C6. No commands needed:
  it starts cycling the moment it boots and never stops.

      white   10 s
      405 nm   5 s
      red      5 s
      dark     5 s   (split three ways, see below)
      -> repeat

  Why the dark phase is split
  ---------------------------
  Dark counts scale with BOTH gain and integration time, so a dark
  taken at 256x / ATIME 99 cannot be subtracted from a reading taken
  at 512x / ATIME 29. The 5 s dark window is therefore divided into
  three ~1.7 s blocks, one at each source's own settings, logged as
  dark_white, dark_v405 and dark_red. Every cycle gives you a matched
  dark for every source, which is what C1-C6 need and what was missing
  from the 4 Dec calibration run.

  Columns
  -------
  Identical to v4, so the existing analysis works unchanged. 'cycle'
  counts complete loops, so you can group or average by cycle.

  Commands (all optional - it runs without any of them)
  -----------------------------------------------------
      h  reprint the CSV header
      p  pause / resume the cycle
      g  cycle the TSL2591 gain
      t  cycle the TSL2591 integration time
      G  step the AS7343 gain of the CURRENT source

  Licence: MIT
*/

#define USE_TEMP 1

#include <string.h>
#include <Adafruit_AS7343.h>
#include <Adafruit_TSL2591.h>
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
  uint16_t      litMs;      // how long this source stays lit
};

Source SOURCES[] = {
  { "white", PIN_WHITE, AS7343_GAIN_128X, 99, 599, 10000 },
  { "v405",  PIN_V405,  AS7343_GAIN_128X,  99, 599,  5000 },
  { "red",   PIN_RED,   AS7343_GAIN_512X, 99, 599,  5000 },
};
const int N_SRC = 3;

const unsigned long DARK_TOTAL_MS = 5000;
const unsigned long DARK_EACH_MS  = DARK_TOTAL_MS / N_SRC;   // ~1666 ms

// ---- cycle state ----------------------------------------------------
// step 0,1,2 = the three sources lit
// step 3,4,5 = dark at source 0,1,2 settings
int           step    = 0;
unsigned long stepEnd = 0;
uint32_t      cycleNo = 1;
bool          paused  = false;

int  active = 0;
bool ledOff = false;

// ---- gain stepping --------------------------------------------------
const as7343_gain_t GAINS[] = {
  AS7343_GAIN_16X,  AS7343_GAIN_32X,  AS7343_GAIN_64X,
  AS7343_GAIN_128X, AS7343_GAIN_256X, AS7343_GAIN_512X
};
const float GAIN_X[] = { 16, 32, 64, 128, 256, 512 };
const int   N_GAINS  = 6;
int         gainIdx  = 4;

// ---- temperature ----------------------------------------------------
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
const int SETTLE_MS = 250;

// ---- TSL2591, FROZEN at 9876x / 600 ms ------------------------------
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
int tslGainIdx = 3;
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
  readTsl();                   // once per segment; 600 ms blocks
}

void printHeader() {
  Serial.println("F1,F2,FZ,F3,F4,F5,FY,FXL,F6,F7,F8,NIR,VIS,"
                 "led,gain,atime,astep,"
                 "tsl_full,tsl_ir,tsl_vis,tsl_gain,tsl_ms,"
                 "temp_c,humid_pct,"
                 "phase,cycle,"
                 "src");
}

void enterStep(int st) {
  step = st;
  if (st < N_SRC) {                       // a lit segment
    active = st;
    ledOff = false;
    applySource();
    stepEnd = millis() + SOURCES[active].litMs;
  } else {                                // a dark segment
    active = st - N_SRC;
    ledOff = true;
    applySource();
    stepEnd = millis() + DARK_EACH_MS;
  }
}

void advance() {
  int next = step + 1;
  if (next >= 2 * N_SRC) { next = 0; cycleNo++; }
  enterStep(next);
}

void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if      (c == 'h') { printHeader(); }
    else if (c == 'p') {
      paused = !paused;
      if (paused) { allLedsOff(); Serial.println("# paused"); }
      else        { Serial.println("# resumed"); enterStep(step); }
    }
    else if (c == 'g') { tslGainIdx = (tslGainIdx + 1) % 4; applyTsl(); readTsl(); }
    else if (c == 't') { tslTimeIdx = (tslTimeIdx + 1) % 4; applyTsl(); readTsl(); }
    else if (c == 'G') {
      gainIdx = (gainIdx + 1) % N_GAINS;
      SOURCES[active].gain = GAINS[gainIdx];
      applySource();
      Serial.print("# AS7343 gain now "); Serial.print(GAIN_X[gainIdx], 0);
      Serial.print("x on "); Serial.println(SOURCES[active].name);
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
  Serial.println(tslOK ? "# TSL2591 found - FROZEN at 9876x / 600 ms"
                       : "# TSL2591 NOT found - logging zeros");
  applyTsl();

  printHeader();
  Serial.println("# free-running: white 10s, 405nm 5s, red 5s, dark 5s (3 x 1.7s)");
  Serial.println("# p = pause/resume,  h = header,  g/t = TSL,  G = AS7343 gain");
  enterStep(0);
}

void loop() {
  handleSerial();
  if (paused) { delay(100); return; }

  updateTemp();
  if ((long)(millis() - stepEnd) >= 0) { advance(); return; }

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
  if (good == 0) { Serial.println("read failed"); delay(300); return; }

  Source &s = SOURCES[active];
  for (int c = 0; c < 13; c++) {
    Serial.print((float)sum[c] / good, 1); Serial.print(",");
  }
  Serial.print(ledOff ? 0 : 1);            Serial.print(",");
  Serial.print(gainValue(s.gain), 1);      Serial.print(",");
  Serial.print(s.atime);                   Serial.print(",");
  Serial.print(s.astep);                   Serial.print(",");
  Serial.print(tFull);                     Serial.print(",");
  Serial.print(tIR);                       Serial.print(",");
  Serial.print(tVis);                      Serial.print(",");
  Serial.print(TSL_GAIN_X[tslGainIdx], 0); Serial.print(",");
  Serial.print(TSL_TIME_MS[tslTimeIdx]);   Serial.print(",");
  Serial.print(tempC, 2);                  Serial.print(",");
  Serial.print(humidPct, 1);               Serial.print(",");
  Serial.print(ledOff ? "dark" : "lit");   Serial.print(",");
  Serial.print(cycleNo);                   Serial.print(",");

  if (ledOff) Serial.print("dark_");
  Serial.println(s.name);                  // src stays LAST

  delay(150);
}