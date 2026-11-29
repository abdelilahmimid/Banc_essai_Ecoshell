#include "bus_rs485.h"
#include "config.h"

static uint32_t derniere_activite_us = 0;   // dernier octet emis ou recu

void bus_init() {
  pinMode(PIN_DE, OUTPUT);
  pinMode(PIN_RE_N, OUTPUT);
  digitalWrite(PIN_DE, LOW);                // en reception au demarrage
  digitalWrite(PIN_RE_N, LOW);
  Serial1.begin(BAUD_BUS, SERIAL_8N2);
  derniere_activite_us = micros();
}

// Le dsPIC et le DYN-200 reperent la fin d'une trame par un silence :
// on laisse au moins 3 ms entre deux trames (1 octet = 0,57 ms a 19 200 bauds).
void bus_attendre_silence() {
  while (micros() - derniere_activite_us < 3000UL) {
  }
}

void bus_vider_reception() {
  while (Serial1.available()) Serial1.read();
}

void bus_envoyer(const uint8_t *octets, uint8_t n) {
  digitalWrite(PIN_RE_N, HIGH);             // reception coupee
  digitalWrite(PIN_DE, HIGH);               // le MAX485 emet
  delayMicroseconds(50);
  Serial1.write(octets, n);
  Serial1.flush();                          // attend le dernier bit
  digitalWrite(PIN_DE, LOW);                // retour en reception
  digitalWrite(PIN_RE_N, LOW);
  derniere_activite_us = micros();
}

uint8_t bus_recevoir(uint8_t *tampon, uint8_t attendu, uint16_t delai_ms) {
  uint8_t recu = 0;
  const uint32_t debut = millis();
  while (recu < attendu && millis() - debut < delai_ms) {
    if (Serial1.available()) {
      tampon[recu++] = Serial1.read();
      derniere_activite_us = micros();
    }
  }
  return recu;
}

uint16_t crc16_modbus(const uint8_t *octets, uint8_t n) {
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < n; i++) {
    crc ^= octets[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
    }
  }
  return crc;
}

uint8_t xor_octets(const uint8_t *octets, uint8_t n) {
  uint8_t x = 0;
  for (uint8_t i = 0; i < n; i++) x ^= octets[i];
  return x;
}
