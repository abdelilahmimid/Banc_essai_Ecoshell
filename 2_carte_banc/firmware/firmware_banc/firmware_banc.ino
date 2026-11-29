// ============================================================================
//  firmware_banc.ino - Arduino Mega du banc d'essai Shell Eco-Marathon (Henallux)
//  Version : voir FIRMWARE_VERSION dans config.h
//
//  Ce fichier ne fait que donner l'ORDRE du cycle. Chaque tache est dans
//  son module (un onglet .h / .cpp) :
//    RECUPERER : liaison_pc, dyn200, vehicule (reponse 0xAA), sonde_temp
//    CALCULER  : frein (pente, fig. 8c), puis regulation (vitesse, fig. 8a v3), ventilation
//    ENVOYER   : vehicule (trame 0x55), frein (D6/D7), ventilation (D42), trame_data
//  Couche bas niveau partagee : bus_rs485 (Serial1, D4/D5, CRC16, XOR).
//  Vue Parametres de l'interface : parametres (SET_CFG, GET_CFG, SAVE_CFG, EEPROM).
//  Reglages fixes : config.h. Reglages de la vue Parametres : parametres (EEPROM).
//  Donnees partagees : donnees.h.
//
//  PAS ENCORE DEDANS : la couche securite (etat FAULT, chiens de garde,
//  frein mecanique D3, seuils de temperature, survitesse...), a ajouter ensemble.
//
//  Bibliotheques a installer : OneWire, DallasTemperature (Miles Burton).
//  Cablage : MAX485 RO -> D19, DI -> D18, DE -> D4, ~RE -> D5 (pas D0/D1 : c'est l'USB).
// ============================================================================
#include "config.h"
#include "donnees.h"
#include "bus_rs485.h"
#include "parametres.h"
#include "liaison_pc.h"
#include "dyn200.h"
#include "vehicule.h"
#include "sonde_temp.h"
#include "regulation.h"
#include "frein.h"
#include "ventilation.h"
#include "trame_data.h"

Consignes consignes;
Mesures   mesures;
Commandes commandes;
EtatBanc  etat = IDLE;

void setup() {
  frein_init();                              // en premier : frein a hysteresis coupe
  ventilation_init();
  parametres_init();                         // reglages de l'EEPROM (sinon valeurs d'usine)
  pinMode(PIN_ENB_PROTO, OUTPUT);
  digitalWrite(PIN_ENB_PROTO, LOW);          // TXS0108 desactive (SPI abandonne)
  liaison_pc_init();
  bus_init();
  sonde_temp_init(mesures);
  dyn200_init();
  Serial.println(F("READY"));
}

void loop() {
  liaison_pc_lire(consignes, etat, commandes);   // en continu
  sonde_temp_gerer(mesures);                     // sans bloquer

  static uint32_t dernier_cycle_ms = 0;
  const uint32_t maintenant = millis();
  if (maintenant - dernier_cycle_ms < PERIODE_MS) return;
  dernier_cycle_ms = maintenant;

  dyn200_lire(mesures);                                      // 1. recuperer
  frein_appliquer(consignes, mesures, etat, commandes);      // 2. calculer et envoyer (D6/D7) : la pente
                                                             //    d'abord, l'anticipation lit commandes.alpha
  regulation_calculer(consignes, mesures, etat, commandes);  //    calculer la vitesse (PI)
  vehicule_echanger(consignes, commandes, mesures);          // 3. envoyer 0x55, recuperer 0xAA
  ventilation_gerer(mesures, etat, commandes);               //    envoyer (D42)
  trame_data_publier(consignes, mesures, commandes, etat);   // 4. envoyer au PC
}
