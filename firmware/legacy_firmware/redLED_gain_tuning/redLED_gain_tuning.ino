#include <Adafruit_AS7343.h>
Adafruit_AS7343 as;

const int PIN_RED = 4;

const as7343_gain_t G[] = {AS7343_GAIN_16X, AS7343_GAIN_32X, AS7343_GAIN_64X,
                           AS7343_GAIN_128X, AS7343_GAIN_256X, AS7343_GAIN_512X};
const float GX[] = {16, 32, 64, 128, 256, 512};
int gi = 2;                       // 64x

uint8_t  atimes[] = {29, 49, 99, 199};
int ti = 2;                       // ATIME 99
const uint16_t ASTEP = 599;

const int   CH[] = {AS7343_CHANNEL_F1, AS7343_CHANNEL_F2, AS7343_CHANNEL_FZ,
                    AS7343_CHANNEL_F3, AS7343_CHANNEL_F4, AS7343_CHANNEL_F5,
                    AS7343_CHANNEL_FY, AS7343_CHANNEL_FXL, AS7343_CHANNEL_F6,
                    AS7343_CHANNEL_F7, AS7343_CHANNEL_F8, AS7343_CHANNEL_NIR,
                    AS7343_CHANNEL_VIS_TL_0};
const char* NM[] = {"F1_405", "F2_425", "FZ_450", "F3_475", "F4_515", "F5_550",
                    "FY_555", "FXL_600", "F6_640", "F7_690", "F8_745",
                    "NIR_855", "VIS"};

void apply() {
  as.setGain(G[gi]);
  as.setATIME(atimes[ti]);
  as.setASTEP(ASTEP);
  delay(300);
}

void setup() {
  pinMode(2, OUTPUT); pinMode(3, OUTPUT); pinMode(4, OUTPUT);
  digitalWrite(2, LOW); digitalWrite(3, LOW);
  digitalWrite(PIN_RED, HIGH);          // red on, others off
  Serial.begin(115200);
  while (!Serial && millis() < 3000);
  if (!as.begin()) { Serial.println("no AS7343"); while (1); }
  apply();
  Serial.println("G = step gain   A = step ATIME");
  for (int i = 0; i < 13; i++) { Serial.print(NM[i]); Serial.print(","); }
  Serial.println("gain,atime,full,pct_full");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == 'G') { gi = (gi + 1) % 6; apply(); }
    if (c == 'A') { ti = (ti + 1) % 4; apply(); }
  }

  uint16_t r[18];
  if (!as.readAllChannels(r)) { delay(200); return; }

  long full = (long)(atimes[ti] + 1) * (ASTEP + 1);
  uint16_t peak = 0;
  for (int i = 0; i < 13; i++) {
    Serial.print(r[CH[i]]); Serial.print(",");
    if (i < 12 && r[CH[i]] > peak) peak = r[CH[i]];   // VIS excluded from peak
  }
  Serial.print(GX[gi], 0);   Serial.print(",");
  Serial.print(atimes[ti]);  Serial.print(",");
  Serial.print(full);        Serial.print(",");
  Serial.println(100.0 * peak / full, 1);

  delay(500);
}