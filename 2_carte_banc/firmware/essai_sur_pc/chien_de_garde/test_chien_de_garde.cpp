// Essai sur PC du chien de garde du PC (firmware 1.4.2)
// Compiler depuis ce dossier :
//   g++ -std=c++17 -w -Istub -I../../firmware_banc -include cctype test_chien_de_garde.cpp ../../firmware_banc/liaison_pc.cpp ../../firmware_banc/parametres.cpp -o test && ./test
#include <EEPROM.h>
#include "parametres.h"
#include "liaison_pc.h"
#include <cassert>
#include <iostream>
uint32_t faux_millis = 0; FauxSerial Serial; int broche_vent=0, broche_vent2=0;
volatile uint16_t TCCR4A, TCCR4B, TCNT4, ICR4, OCR4A, OCR4B;
void trame_data_remettre_a_zero() {}
FausseEEPROM EEPROM; uint16_t crc16_modbus(const uint8_t*, uint8_t){return 0;}
int main() {
  parametres_usine(); Consignes c{}; EtatBanc etat = IDLE; Commandes cmd{};
  auto envoyer=[&](const char*s){Serial.entree+=s; liaison_pc_lire(c,etat,cmd);};
  faux_millis=1000; envoyer("PING\n");
  faux_millis=5000; liaison_pc_lire(c,etat,cmd); assert(etat==IDLE);           // a l'arret : rien
  envoyer("START\n"); envoyer("SET_SPEED:20\n"); envoyer("SET_SLOPE:3\n"); assert(etat==RUNNING);
  for (int t=5000;t<=6900;t+=100){ faux_millis=t; if(t%500==0) envoyer("PING\n"); else liaison_pc_lire(c,etat,cmd);} 
  assert(etat==RUNNING && c.vitesse_kmh==20.0f);                               // PING regulier : continue
  faux_millis=6900; liaison_pc_lire(c,etat,cmd);
  faux_millis=8400; liaison_pc_lire(c,etat,cmd); assert(etat==RUNNING);         // 1,5 s de silence
  faux_millis=8600; liaison_pc_lire(c,etat,cmd); assert(etat==STOPPED && c.vitesse_kmh==0 && c.pente_pct==0);
  assert(Serial.sortie.find("WARN:PC_SILENCE")!=std::string::npos);
  envoyer("PAUSE\n"); // PAUSE apres STOP : etat PAUSED, le chien relance si silence
  std::cout<<"chien de garde OK\n";
}
