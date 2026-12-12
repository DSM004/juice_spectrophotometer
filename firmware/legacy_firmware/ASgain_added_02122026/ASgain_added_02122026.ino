/*
  spectro_csv_v3b.ino
  ---------------------------------------------------------------
  Two-LED juice spectrophotometer, now with a second detector.
  Board  : Arduino Nano 33 BLE Sense Rev2
  Sensors: AS7343  (I2C 0x39)  transmission at 0 deg
           TSL2591 (I2C 0x29)  scatter at 90 deg  -- OPTIONAL

  Changes from v3
  ---------------
  A. 'G' steps the AS7343 gain at runtime, so experiment C3 (gain
     linearity) can be run without reflashing between points. It changes
     the ACTIVE source only, and the gain is already logged in the
     'gain' column, so nothing downstream needs to change.
  B. Board temperature and humidity on every row, for experiment C5
     (temperature coefficient). New columns temp_c and humid_pct sit
     BEFORE 'src', which stays last.

  Changes from v2
  ---------------
  1. printHeader() and the 'h' command.  The Nano has native USB, so
     opening the serial port does NOT reset the board.  Without a way to
     ask for the header, logger_v3.py waits 18 s and then guesses the
     column names.  Now it just asks.
  2. TSL2591 added, but NON-FATAL.  If it is absent the sketch logs
     zeros in its columns and carries on.  A missing scatter sensor must
     never cost you a juice run.
  3. AS7343 failure blinks the built-in LED instead of hanging silently.
     A dead I2C wire used to look exactly like a dead board.
  4. 'src' is still the LAST column, so the existing analysis scripts
     keep working.  The new tsl_* columns sit before it.

  Serial commands (single characters)
  -----------------------------------
      w  white LED      gain 256x, ATIME 99
      v  405 nm LED     gain 32x,  ATIME 29
      d  LEDs off, settings unchanged  -> dark reading
      h  reprint the CSV header
      g  cycle the TSL2591 gain: 1x -> 25x -> 428x -> 9876x -> 1x
      t  cycle the TSL2591 integration time: 100 -> 200 -> 300 -> 600 ms
      G  step the AS7343 gain of the ACTIVE source:
         16x -> 32x -> 64x -> 128x -> 256x -> 512x -> 16x
         ATIME and ASTEP are deliberately NOT touched: gain alone sets
         the percentage of full scale, so a gain sweep is a clean
         single-variable experiment.

  'd' keeps the active source's gain and integration time, because dark
  counts scale with both.  A dark taken at 32x cannot be subtracted from
  a reading taken at 256x.

  Licence: MIT
*/

#define USE_TEMP 1      // set to 0 if Arduino_HS300x is not installed

#include <Adafruit_AS7343.h>
#include <Adafruit_TSL2591.h>
#if USE_TEMP
  #include <Arduino_HS300x.h>   // Library Manager: "Arduino_HS300x"
#endif

Adafruit_AS7343  as7343;
Adafruit_TSL2591 tsl = Adafruit_TSL2591(2591);

const int PIN_WHITE = 2;
const int PIN_V405  = 3;

struct Source {
  const char*   name;
  int           pin;
  as7343_gain_t gain;
  uint8_t       atime;
  uint16_t      astep;
};

// MEASURE these on the water blank and freeze them for the whole series.
Source SOURCES[] = {
  { "white", PIN_WHITE, AS7343_GAIN_256X, 99, 599 },
  { "v405",  PIN_V405,  AS7343_GAIN_64X,  29, 599 },
};

int  active = 0;        // index into SOURCES
bool ledOff = false;    // true = dark reading at the active settings

// ---- C3: runtime gain stepping -------------------------------------
// The sweep for experiment C3. 512x is included so you can see where
// the response leaves the straight line; if it clips at 512x that is
// the result, not a fault.
const as7343_gain_t GAINS[] = {
  AS7343_GAIN_16X,  AS7343_GAIN_32X,  AS7343_GAIN_64X,
  AS7343_GAIN_128X, AS7343_GAIN_256X, AS7343_GAIN_512X
};
const float GAIN_X[]  = { 16, 32, 64, 128, 256, 512 };
const int   N_GAINS   = 6;
int         gainIdx   = 4;    // start at 256x, the white working gain

// ---- C5: board temperature -----------------------------------------
// The HS300x sits on the Nano itself, so this is the temperature of the
// hardware rather than of the room, which is what matters: the LED
// forward voltage moves about -3.5 mV/degC and drags the drive current
// with it.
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
// Bench default is the LOWEST gain and the SHORTEST integration: on the
// bench in room light anything higher saturates instantly.  Once the
// sensor is behind the 90 deg port, in the dark, raise both with 'g'
// and 't' until the water blank reads a few hundred counts.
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

void applyTsl() {
  if (!tslOK) return;
  tsl.setGain(TSL_GAINS[tslGainIdx]);
  tsl.setTiming(TSL_TIMES[tslTimeIdx]);
}

// AS7343 gain enum is ordered 0.5x, 1x, 2x, 4x ... so gain = 0.5 * 2^enum
float gainValue(as7343_gain_t g) { return 0.5f * (1 << (int)g); }

void applySource() {
  digitalWrite(PIN_WHITE, LOW);
  digitalWrite(PIN_V405,  LOW);
  Source &s = SOURCES[active];
  as7343.setGain(s.gain);
  as7343.setATIME(s.atime);
  as7343.setASTEP(s.astep);
  if (!ledOff) digitalWrite(s.pin, HIGH);
  delay(SETTLE_MS);
}

void printHeader() {
  Serial.println("F1,F2,FZ,F3,F4,F5,FY,FXL,F6,F7,F8,NIR,VIS,"
                 "led,gain,atime,astep,"
                 "tsl_full,tsl_ir,tsl_vis,tsl_gain,tsl_ms,"
                 "temp_c,humid_pct,"
                 "src");
}

void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if      (c == 'w') { active = 0; ledOff = false; applySource(); }
    else if (c == 'v') { active = 1; ledOff = false; applySource(); }
    else if (c == 'd') {             ledOff = true;  applySource(); }
    else if (c == 'h') { printHeader(); }
    else if (c == 'g') { tslGainIdx = (tslGainIdx + 1) % 4; applyTsl(); }
    else if (c == 't') { tslTimeIdx = (tslTimeIdx + 1) % 4; applyTsl(); }
    // C3: step the AS7343 gain of the active source and re-apply it.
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

// Blink forever. Used only when the AS7343 is missing, so that a loose
// I2C wire announces itself instead of looking like a dead board.
void panicBlink() {
  pinMode(LED_BUILTIN, OUTPUT);
  while (1) {
    digitalWrite(LED_BUILTIN, HIGH); delay(150);
    digitalWrite(LED_BUILTIN, LOW);  delay(150);
  }
}

void setup() {
  // LED pins first: if Serial never connects, the lamp must still work.
  pinMode(PIN_WHITE, OUTPUT);
  pinMode(PIN_V405,  OUTPUT);
  digitalWrite(PIN_WHITE, LOW);
  digitalWrite(PIN_V405,  LOW);

  Serial.begin(115200);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);   // don't deadlock

  if (!as7343.begin()) {
    Serial.println("# AS7343 not found - check SDA/SCL/3V3/GND");
    panicBlink();
  }

#if USE_TEMP
  tempOK = HS300x.begin();
  Serial.println(tempOK ? "# HS300x found - logging temp_c and humid_pct"
                        : "# HS300x NOT found - logging -999 in temp columns");
  updateTemp();
#else
  Serial.println("# temperature logging compiled out (USE_TEMP 0)");
#endif

  // The scatter channel is a bonus, not a dependency.
  tslOK = tsl.begin();
  Serial.println(tslOK ? "# TSL2591 found at 0x29"
                       : "# TSL2591 NOT found - logging zeros in tsl_* columns");
  applyTsl();

  // Keep gainIdx consistent with whatever SOURCES says at boot.
  for (int i = 0; i < N_GAINS; i++)
    if (GAINS[i] == SOURCES[active].gain) gainIdx = i;

  applySource();
  printHeader();
}

void loop() {
  handleSerial();
  updateTemp();

  // ---------------- AS7343: average N_AVERAGE reads ----------------
  uint16_t r[18];
  uint32_t sum[13] = {0};
  int good = 0;

  for (int i = 0; i < N_AVERAGE; i++) {
    if (!as7343.readAllChannels(r)) { delay(50); continue; }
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

  // ---------------- TSL2591: one read ----------------
  // getFullLuminosity() blocks for the integration time, so this adds
  // 100 ms at the default setting. One read, not ten: the TSL2591 is
  // far quieter than the AS7343 and averaging would only slow the loop.
  uint16_t tFull = 0, tIR = 0, tVis = 0;
  if (tslOK) {
    uint32_t lum = tsl.getFullLuminosity();
    tIR   = lum >> 16;
    tFull = lum & 0xFFFF;
    tVis  = (tFull > tIR) ? (tFull - tIR) : 0;
  }

  // ---------------- one CSV row ----------------
  Source &s = SOURCES[active];
  for (int c = 0; c < 13; c++) {
    Serial.print((float)sum[c] / good, 1);
    Serial.print(",");
  }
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

  if (ledOff) Serial.print("dark_");
  Serial.println(s.name);                     // src stays LAST

  delay(500);
}