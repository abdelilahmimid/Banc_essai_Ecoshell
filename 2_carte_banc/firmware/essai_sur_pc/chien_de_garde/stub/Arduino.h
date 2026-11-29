#pragma once
// Faux Arduino.h pour essayer le code du firmware sur PC (g++)
#include <cstdint>
#include <cmath>
#include <cstring>
#include <cstdlib>
#include <cstdio>
#include <string>
#include <algorithm>
using std::fabs;
using std::isnan;
template<class A, class B> auto min(A a, B b) -> decltype(a+b) { return a < b ? a : b; }
template<class A, class B> auto max(A a, B b) -> decltype(a+b) { return a > b ? a : b; }
extern uint32_t faux_millis;
inline uint32_t millis() { return faux_millis; }
template<class T> T constrain(T x, T a, T b){return x<a?a:(x>b?b:x);}
#ifndef PI
#define PI 3.14159265358979f
#endif
// F() : texte en memoire flash sur la Mega ; ici une simple chaine
class __FlashStringHelper;
#define F(x) (reinterpret_cast<const __FlashStringHelper *>(x))
// Timer 4 du frein (registres simules)
extern volatile uint16_t TCCR4A, TCCR4B, TCNT4, ICR4, OCR4A, OCR4B;
#define _BV(b) (1u << (b))
#define COM4A1 7
#define COM4B1 5
#define COM4B0 4
#define WGM41 1
#define WGM43 4
#define CS40 0
inline void noInterrupts() {}
inline void interrupts() {}
#define HIGH 1
#define LOW 0
#define OUTPUT 1
inline void pinMode(uint8_t, uint8_t) {}
extern int broche_vent;
extern int broche_vent2;
inline void digitalWrite(uint8_t p, uint8_t v) { if (p == 42) broche_vent = v; if (p == 43) broche_vent2 = v; }
// Serial : tout ce qui est ecrit va dans une chaine que le test relit
struct FauxSerial {
  std::string sortie;
  void begin(unsigned long) {}
  std::string entree;
  int available() { return (int)entree.size(); }
  int read() { if (entree.empty()) return -1; int c=(unsigned char)entree[0]; entree.erase(0,1); return c; }
  void print(const char *s) { sortie += s; }
  void print(char c) { sortie += c; }
  void print(const __FlashStringHelper *s) { sortie += reinterpret_cast<const char *>(s); }
  void print(float v, int d = 2) { char b[32]; snprintf(b, sizeof b, "%.*f", d, v); sortie += b; }
  void print(double v, int d = 2) { print((float)v, d); }
  void print(int v) { sortie += std::to_string(v); }
  void print(unsigned v) { sortie += std::to_string(v); }
  void print(long v) { sortie += std::to_string(v); }
  void print(unsigned long v) { sortie += std::to_string(v); }
  template<class T> void println(T v) { print(v); sortie += "\n"; }
  void println(float v, int d) { print(v, d); sortie += "\n"; }
  void println(const __FlashStringHelper *s) { print(s); sortie += "\n"; }
  void println() { sortie += "\n"; }
};
extern FauxSerial Serial;
