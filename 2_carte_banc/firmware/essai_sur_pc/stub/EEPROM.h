#pragma once
#include <cstring>
#include <cstdint>
// fausse EEPROM de 4 ko
struct FausseEEPROM {
  uint8_t octets[4096];
  FausseEEPROM() { memset(octets, 0xFF, sizeof octets); }
  template<class T> void get(int adr, T &v) { memcpy(&v, octets + adr, sizeof(T)); }
  template<class T> void put(int adr, const T &v) { memcpy(octets + adr, &v, sizeof(T)); }
};
extern FausseEEPROM EEPROM;
