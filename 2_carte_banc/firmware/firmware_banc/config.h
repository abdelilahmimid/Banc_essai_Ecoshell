// ============================================================================
//  config.h - les reglages FIXES du firmware du banc (broches, cycle, bus...)
//  Banc d'essai Shell Eco-Marathon, Henallux
//  Les reglages que l'interface peut changer (masse, rayons, Kp, Ki, plages,
//  temperature critique...) ne sont PAS ici : ils sont dans parametres.cpp
//  (valeurs d'usine et plages acceptees) et dans l'EEPROM de la Mega.
// ============================================================================
#pragma once
#include <Arduino.h>

#define FIRMWARE_VERSION "1.4.2"

// ---- Liaisons ---------------------------------------------------------------
const uint32_t BAUD_PC  = 115200;        // USB vers l'interface
const uint32_t BAUD_BUS = 19200;         // bus RS-485 (impose par le Modbus du DYN-200)
// format du bus : 8 bits, sans parite, 2 bits de stop (SERIAL_8N2, dans bus_rs485.cpp)

// ---- Broches (Arduino Mega) -------------------------------------------------
// MAX485 : RO -> D19 (RX1), DI -> D18 (TX1)
const uint8_t PIN_DE         = 4;        // ENB_L : 1 = le MAX485 emet
const uint8_t PIN_RE_N       = 5;        // ENB_R : 1 = reception coupee
const uint8_t PIN_FREIN_HAUT = 6;        // OC4A -> HI du driver U5 (plaque : grille du MOSFET)
const uint8_t PIN_FREIN_BAS  = 7;        // OC4B -> LI du driver U5 (inutilisee sur plaque)
const uint8_t PIN_VENT       = 42;       // relais K1 (ventilateur 1) ; carte telle quelle : K1 et K2
const uint8_t PIN_VENT2      = 43;       // relais K2 (ventilateur 2), seulement apres la reprise
// Ventilateurs : carte telle quelle, un seul fil (D42) commande K1 et K2 -> 0.
// Apres la reprise (piste R23 -> R5 coupee, fil R5 -> D43) -> 1 : K1 sur D42, K2 sur D43.
#ifndef VENT_DEUX_FILS
#define VENT_DEUX_FILS 0
#endif
const uint8_t PIN_TEMP       = 48;       // sonde DS18B20 (1-Wire)
const uint8_t PIN_ENB_PROTO  = 49;       // OE du TXS0108 : SPI abandonne, tenu a 0

// ---- Chien de garde du PC (1.4.2) ------------------------------------------
// Essai en cours (RUNNING ou PAUSED) et plus aucune commande du PC depuis ce delai
// (cable USB arrache, PC fige, interface fermee) : la Mega fait comme un STOP.
// L'interface envoie un PING toutes les 0,5 s : 2 s = 4 PING perdus de suite.
const uint32_t PC_SILENCE_MS = 2000;

// ---- Cycle --------------------------------------------------------------------
const uint16_t PERIODE_MS = 100;         // un cycle de la Mega
const float    Ts         = 0.1f;        // s, meme valeur en secondes

// ---- Regulation de vitesse (fig. 8a v3) ---------------------------------------
// Kp, Ki, rampes, plages et coefficients c_v, c_p : voir parametres.cpp
const float k_Umin          = 0.8f;      // U_min = k_Umin x c_v x v (marge contre l'erreur de modele)
const float I_VIDE_MOTEUR_A = 0.147f;    // courant a vide du maxon RE 50 -> c_0 = 0,147 x R
const float GRAVITE         = 9.81f;     // m/s2

// ---- Pente et frein a hysteresis (fig. 8c v2) ---------------------------------
// c_alpha et alpha maxi : voir parametres.cpp
const float    rampe_alpha = 0.5f;       // par s : alpha change d'au plus 0,05 par cycle
const uint16_t TIMER4_TOP  = 400;        // 16 MHz / (2 x 400) = 20 kHz
const uint8_t  TEMPS_MORT  = 8;          // pas du Timer 4 = 0,5 us

// ---- Frein : table d'etalonnage et correction par le couple (1.4.0) ----------
// Mode du frein (choisi a la compilation) :
//   0 = LINEAIRE : alpha = c_alpha x pente, comme la 1.3.0 -> pour l'ETALONNAGE
//   1 = TABLE    : couple voulu -> courant lu dans la table de frein.cpp -> alpha
//   2 = COUPLE   : TABLE + correction lente par le couple mesure au DYN-200
#ifndef FREIN_MODE
#define FREIN_MODE 0
#endif
// Montage du DYN-200 : couple lu = couple du frein x MONTAGE_RAPPORT / MONTAGE_RENDEMENT
//   maquette de test (DYN-200 accouple au frein) : 1.0 et 1.0
//   banc (DYN-200 sur l'arbre 1, courroie 72/18)      : 4.0 et 0.97
const float MONTAGE_RAPPORT   = 1.0f;
const float MONTAGE_RENDEMENT = 1.0f;
// Correction par le couple (mode 2). Ecart compte au frein, en N.m.
const float   CORR_GAIN        = 0.018f;  // alpha par N.m d'ecart et par cycle : environ 2 s
const float   CORR_PAS_MAX     = 0.01f;   // variation maxi de la correction par cycle
const float   CORR_TOR_MAX     = 10.0f;   // N.m : au-dela (2 x le DYN-200 de 5 N.m), mesure rejetee
const float   CORR_ZONE_MORTE  = 0.01f;   // N.m au frein : en dessous, on ne corrige pas
const float   CORR_MAX         = 0.25f;   // correction maxi (bobine chaude : environ +0,18)
const float   CORR_V_MIN_TRMIN = 30.0f;   // l'arbre du DYN-200 doit tourner
const float   CORR_ACCEL_MAX   = 5.0f;    // tr/min par s : vitesse stable (volant d'inertie)
const uint8_t CORR_CYCLES_STABLES = 5;    // conditions vraies depuis 0,5 s avant de corriger
const uint8_t CORR_MOYENNE     = 5;       // couple moyen sur 5 cycles (0,5 s)

// ---- DYN-200 (Modbus RTU) ---------------------------------------------------
const uint8_t  ADRESSE_DYN200          = 1;
const uint16_t DELAI_REPONSE_DYN200_MS = 60;
const uint8_t  ECHECS_AVANT_PERTE      = 3;   // 300 ms sans reponse -> rs485=LOST
const float    ECHELLE_VITESSE         = 10.0f;   // brut 11041 = 1104,1 tr/min
const float    ECHELLE_PUISSANCE       = 100.0f;  // brut 104 = 1,04 W

// ---- Vehicule (trames 0x55 / 0xAA) ------------------------------------------
const uint8_t  ENTETE_BANC                = 0x55;
const uint8_t  ENTETE_VEHICULE            = 0xAA;
const uint8_t  LONGUEUR_TRAME             = 10;
const uint16_t DELAI_REPONSE_VEHICULE_MS  = 20;
const uint8_t  ORDRE_ARRET  = 0;         // valeurs proposees, a valider avec l'auteur de la trame
const uint8_t  ORDRE_MARCHE = 1;

// ---- Sonde de temperature et ventilation --------------------------------------
const uint16_t TEMP_CONVERSION_MS  = 800;   // 750 ms max en 12 bits + marge
const uint16_t TEMP_FRAICHE_MS     = 2500;  // au-dela, la mesure est trop vieille
const uint8_t  TEMP_REPETITIONS_85 = 3;     // 85,0 lu 3 fois de suite -> sonde bloquee
const float    VENT_SEUIL_USINE_C  = 45.0f; // temperature critique d'usine (reglable : SET_CFG:T_CRITIQUE)
