// ============================================================================
//  parametres - les reglages envoyes par la vue Parametres de l'interface
//  Gardes dans l'EEPROM de la Mega : ils restent apres une coupure.
//  Commandes (liaison_pc) :
//    SET_CFG:CLE=valeur  -> OK:CLE=valeur | ERR:RANGE:CLE | ERR:KEY:CLE | ERR:BUSY
//    GET_CFG             -> CFG;CLE=valeur;...;C_ALPHA=...
//    SAVE_CFG            -> OK:SAVED (ecrit l'EEPROM)
//    DEFAULT_CFG         -> OK:DEFAULT (valeurs d'usine, ecrites dans l'EEPROM)
//  La Mega recalcule ses coefficients (K) a chaque changement.
// ============================================================================
#pragma once
#include <Arduino.h>

// Reglages modifiables (memes noms que les cles de SET_CFG, en minuscules)
struct Parametres {
  // prototype
  float masse_kg;          // vehicule + pilote
  float r_roue_m;          // rayon de la roue motrice
  float i_pignons;         // rapport des pignons du prototype
  float k_moteur;          // N.m/A = V.s/rad (maxon RE 50)
  float r_moteur;          // ohm, moteur + carte du vehicule
  // banc
  float r_rouleau_m;       // rayon du rouleau
  float i_courroie;        // rapport de la courroie (arbre 1 / arbre 2)
  // frein a hysteresis
  float k_frein;           // N.m par A
  float r_bobine;          // ohm
  float u_frein;           // V, alimentation du frein
  // ventilateurs
  float t_critique_c;      // degres C : marche au-dessus (mode automatique)
  // regulation de vitesse (mode expert de l'interface)
  float kp;                // V par km/h
  float ki;                // V par km/h et par s
  float rampe_cons;        // km/h par s
  float rampe_d_cycle;     // variation maxi de D par cycle de 100 ms
  // plages des cartes
  float v_max;             // km/h
  float p_max;             // %
  float u_mot_max;         // V
  float i_mot_max;         // A (limite de courant de la carte du vehicule)
  float d_max;             // rapport cyclique maxi
  float alpha_max;         // commande maxi du frein
};

// Coefficients que la Mega en deduit
struct Coefficients {
  float spd_vers_kmh;            // km/h par tr/min du rouleau
  float c_v;                     // V par km/h : anticipation de la vitesse
  float c_p;                     // V par %    : anticipation de la pente
  float c_0;                     // V          : courant a vide
  float c_alpha;                 // alpha par % de pente
  float mb_par_pourcent;         // N.m au frein (arbre 2) par % de pente
  float couple_frein_par_alpha;  // N.m sur l'arbre 2 pour alpha = 1
};

extern Parametres   P;
extern Coefficients K;

enum ResultatCfg : uint8_t { CFG_OK, CFG_CLE_INCONNUE, CFG_HORS_PLAGE, CFG_FIGE };

void        parametres_init();                              // EEPROM valide, sinon valeurs d'usine
void        parametres_usine();                             // valeurs d'usine (en memoire)
bool        parametres_sauver();                            // ecrit l'EEPROM
ResultatCfg parametres_regler(const char *cle, float valeur, bool essai_en_cours);
bool        parametres_lire(const char *cle, float &valeur);
void        parametres_envoyer();                           // ligne CFG;... vers le PC
