/*
  i2c_scan.ino
  ---------------------------------------------------------------
  Lists every device answering on the I2C bus.
  Board: Arduino Nano 33 BLE Sense Rev2

  Expected after the TSL2591 is wired:
      0x29   TSL2591
      0x39   AS7343

  Run this BEFORE spectro_csv_v3. If an address is missing it is a
  wiring fault, and no amount of firmware will fix it.

  Licence: MIT
*/

#include <Wire.h>

void setup() {
  Serial.begin(115200);
  unsigned long t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);

  Wire.begin();
  Serial.println();
  Serial.println("I2C scan");
  Serial.println("--------");
}

void loop() {
  int found = 0;

  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.print("  found 0x");
      if (addr < 16) Serial.print("0");
      Serial.print(addr, HEX);

      // name the ones this project expects
      if      (addr == 0x29) Serial.print("   TSL2591");
      else if (addr == 0x39) Serial.print("   AS7343");
      else if (addr == 0x3C) Serial.print("   OLED (if you wired it for I2C)");
      Serial.println();
      found++;
    }
  }

  if (found == 0) {
    Serial.println("  nothing on the bus.");
    Serial.println("  -> SDA and SCL swapped, or no power to either sensor.");
  } else {
    Serial.print("  ");
    Serial.print(found);
    Serial.println(" device(s).");
  }

  Serial.println();
  delay(4000);
}