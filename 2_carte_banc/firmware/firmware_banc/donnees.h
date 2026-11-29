// ============================================================================
//  donnees.h - les 4 boites partagees entre les modules
//  Les modules ne se parlent QUE par ces structures.
// ============================================================================
#pragma once
#include <Arduino.h>

enum EtatBanc : uint8_t { IDLE, RUNNING, PAUSED, STOPPED };   // FAULT : couche securite, plus tard

enum EtatSonde : uint8_t { SONDE_ABSENTE, SONDE_BLOQUEE_85, SONDE_OK };

// Ce que l'interface demande (SET_SPEED, SET_SLOPE)
struct Consignes {
  float vitesse_kmh = 0.0f;
  float pente_pct   = 0.0f;
};

// Ce que la Mega recupere
struct Mesures {
  // DYN-200
  bool  dyn_ok = false;                  // lu pendant ce cycle
  bool  dyn_perdu = true;                // 3 echecs de suite
  float couple_Nm = 0.0f;
  float vitesse_rouleau_trmin = 0.0f;
  float puissance_W = 0.0f;
  // vehicule (reponse 0xAA)
  bool  vehicule_ok = false;             // reponse valide pendant ce cycle
  bool  U_bat_recue = false;             // au moins une reponse depuis le demarrage
  float U_bat_V = 0.0f, I_bat_A = 0.0f, U_mot_V = 0.0f, I_mot_A = 0.0f;
  // sonde DS18B20 (temperature du disque du frein mecanique)
  EtatSonde sonde = SONDE_ABSENTE;
  float     temperature_C = 0.0f;
  uint32_t  temperature_ms = 0;          // instant de la derniere mesure valide (0 = jamais)
};

// Ce que la Mega envoie
struct Commandes {
  uint16_t D_pourmille = 0;              // vers le vehicule (trame 0x55)
  uint8_t  ordre = 0;                    // ORDRE_ARRET ou ORDRE_MARCHE
  float    alpha = 0.0f;                 // frein a hysteresis
  uint8_t  brake_pwm = 0;                // alpha x 255, pour l'interface
  float    mb_voulu_Nm = 0.0f;           // couple demande au frein (arbre du frein)
  float    alpha_corr = 0.0f;            // correction par le couple mesure (mode 2)
  float    pente_frein_pct = 0.0f;       // pente que le frein applique vraiment (anticipation du PI)
  bool     vent1 = false;                // relais K1 (ventilateur 1) : etat reel
  bool     vent2 = false;                // relais K2 (ventilateur 2) : etat reel
  bool     vent_manuel = false;          // mode manuel (SET_FAN:ON/OFF, SET_FAN:1:ON...)
  bool     vent_force1 = false;          // en manuel : marche demandee pour le ventilateur 1
  bool     vent_force2 = false;          // en manuel : marche demandee pour le ventilateur 2
};
