// ============================================================================
//  bus_rs485 - couche basse du bus RS-485 (Serial1, MAX485, D4/D5)
//  Partagee par le DYN-200 (Modbus) et le vehicule (trames 0x55 / 0xAA).
//  La Mega est la seule a prendre la parole.
// ============================================================================
#pragma once
#include <Arduino.h>

void     bus_init();
void     bus_attendre_silence();                       // au moins 3 ms sans octet
void     bus_vider_reception();
void     bus_envoyer(const uint8_t *octets, uint8_t n); // emission puis retour en reception
uint8_t  bus_recevoir(uint8_t *tampon, uint8_t attendu, uint16_t delai_ms);
uint16_t crc16_modbus(const uint8_t *octets, uint8_t n);
uint8_t  xor_octets(const uint8_t *octets, uint8_t n);
