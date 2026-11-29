#include "parametres.h"
#include "config.h"
#include "bus_rs485.h"     // crc16_modbus
#include <EEPROM.h>

Parametres   P;
Coefficients K;

// Une ligne par reglage : cle de SET_CFG, place dans P, plage acceptee, valeur d'usine,
// et s'il peut changer pendant un essai.
// Le maxi de chaque plage est le maxi MATERIEL : la Mega refuse au-dela (ERR:RANGE).
// Pendant un essai (RUNNING, PAUSED) : seuls la regulation, la ventilation et les
// limites changent ; les constantes physiques (masse, rayons, rapports, moteur, frein)
// restent figees, sinon l'essai serait calcule avec deux jeux de valeurs (ERR:BUSY).
const bool FIGE = false, EN_ESSAI = true;
struct Reglage {
  const char *cle;
  float Parametres::*champ;
  float mini, maxi, usine;
  bool en_essai;
};

static const Reglage REGLAGES[] = {
  {"MASSE_KG",    &Parametres::masse_kg,      40.0f,  250.0f,  115.0f, FIGE},
  {"R_ROUE_M",    &Parametres::r_roue_m,      0.10f,  0.40f,   0.254f, FIGE},
  {"I_PIGNONS",   &Parametres::i_pignons,     1.0f,   30.0f,   8.25f, FIGE},
  {"K_MOTEUR",    &Parametres::k_moteur,      0.005f, 0.5f,    0.0604f, FIGE},
  {"R_MOTEUR",    &Parametres::r_moteur,      0.01f,  5.0f,    0.344f, FIGE},
  {"R_ROULEAU_M", &Parametres::r_rouleau_m,   0.03f,  0.15f,   0.078f, FIGE},
  {"I_COURROIE",  &Parametres::i_courroie,    1.0f,   10.0f,   4.0f, FIGE},
  {"K_FREIN",     &Parametres::k_frein,       0.5f,   20.0f,   3.75f, FIGE},
  {"R_BOBINE",    &Parametres::r_bobine,      20.0f,  200.0f,  64.0f, FIGE},
  {"U_FREIN",     &Parametres::u_frein,       12.0f,  30.0f,   24.0f, FIGE},
  {"T_CRITIQUE",  &Parametres::t_critique_c,  10.0f,  95.0f,   VENT_SEUIL_USINE_C, EN_ESSAI},
  {"KP",          &Parametres::kp,            0.0f,   20.0f,   1.97f, EN_ESSAI},
  {"KI",          &Parametres::ki,            0.0f,   10.0f,   0.272f, EN_ESSAI},
  {"RAMPE_CONS",  &Parametres::rampe_cons,    0.1f,   5.0f,    1.0f, EN_ESSAI},
  {"RAMPE_D",     &Parametres::rampe_d_cycle, 0.005f, 0.2f,    0.02f, EN_ESSAI},
  {"V_MAX",       &Parametres::v_max,         1.0f,   30.0f,   30.0f, EN_ESSAI},
  {"P_MAX",       &Parametres::p_max,         0.0f,   6.0f,    6.0f, EN_ESSAI},
  {"U_MOT_MAX",   &Parametres::u_mot_max,     1.0f,   36.0f,   36.0f, EN_ESSAI},
  {"I_MOT_MAX",   &Parametres::i_mot_max,     1.0f,   20.0f,   20.0f, EN_ESSAI},
  {"D_MAX",       &Parametres::d_max,         0.05f,  0.95f,   0.95f, EN_ESSAI},
  {"ALPHA_MAX",   &Parametres::alpha_max,     0.0f,   0.95f,   0.95f, EN_ESSAI},
};
static const uint8_t NB_REGLAGES = sizeof(REGLAGES) / sizeof(REGLAGES[0]);

// ---- Coefficients ------------------------------------------------------------
static void calculer_coefficients() {
  const float force_par_pourcent = P.masse_kg * GRAVITE / 100.0f;      // N par % de pente
  // vitesse du rouleau : tour/min -> km/h
  K.spd_vers_kmh = 2.0f * PI * P.r_rouleau_m * 60.0f / 1000.0f;
  // moteur : tension pour rouler (contre-tension) et courant pour monter la pente
  K.c_v = P.k_moteur * P.i_pignons / (P.r_roue_m * 3.6f);
  K.c_p = force_par_pourcent * P.r_roue_m / P.i_pignons / P.k_moteur * P.r_moteur;
  K.c_0 = I_VIDE_MOTEUR_A * P.r_moteur;
  // frein : couple sur l'arbre 2 -> courant -> tension -> alpha
  K.mb_par_pourcent = force_par_pourcent * P.r_rouleau_m / P.i_courroie;
  K.c_alpha = K.mb_par_pourcent / P.k_frein * P.r_bobine / P.u_frein;
  K.couple_frein_par_alpha = P.u_frein / P.r_bobine * P.k_frein;
}

// ---- Valeurs d'usine -----------------------------------------------------------
void parametres_usine() {
  for (uint8_t i = 0; i < NB_REGLAGES; i++) P.*(REGLAGES[i].champ) = REGLAGES[i].usine;
  calculer_coefficients();
}

// ---- EEPROM : entete + reglages + CRC --------------------------------------------
struct Entete {
  uint16_t magique;
  uint8_t  version;
  uint8_t  taille;
};
static const uint16_t EEPROM_MAGIQUE = 0xBA2C;
static const uint8_t  EEPROM_VERSION = 2;   // 2 : T_ECART retire (1.4.1)
static const int      ADR_ENTETE     = 0;
static const int      ADR_REGLAGES   = sizeof(Entete);
static const int      ADR_CRC        = sizeof(Entete) + sizeof(Parametres);

bool parametres_sauver() {
  const Entete e = {EEPROM_MAGIQUE, EEPROM_VERSION, (uint8_t)sizeof(Parametres)};
  EEPROM.put(ADR_ENTETE, e);
  EEPROM.put(ADR_REGLAGES, P);                 // put n'ecrit que les octets qui changent
  const uint16_t crc = crc16_modbus((const uint8_t *)&P, sizeof(Parametres));
  EEPROM.put(ADR_CRC, crc);
  Parametres relu;
  EEPROM.get(ADR_REGLAGES, relu);
  return memcmp(&relu, &P, sizeof(Parametres)) == 0;
}

// Tolerance d'un millionieme de la plage : strtod de la Mega lit "0.1000" un cran
// sous 0.1f (calcul en float 32 bits). Sans elle, une valeur posee pile sur une
// borne (Rampe de consigne = 0,1) etait refusee (ERR:RANGE).
static float tolerance(const Reglage &r) { return 1e-6f * (r.maxi - r.mini); }

static bool dans_la_plage(const Reglage &r, float v) {
  const float tol = tolerance(r);
  return !isnan(v) && v >= r.mini - tol && v <= r.maxi + tol;
}

void parametres_init() {
  Entete e;
  EEPROM.get(ADR_ENTETE, e);
  Parametres lu;
  EEPROM.get(ADR_REGLAGES, lu);
  uint16_t crc;
  EEPROM.get(ADR_CRC, crc);

  bool valide = e.magique == EEPROM_MAGIQUE && e.version == EEPROM_VERSION
             && e.taille == sizeof(Parametres)
             && crc == crc16_modbus((const uint8_t *)&lu, sizeof(Parametres));
  for (uint8_t i = 0; valide && i < NB_REGLAGES; i++)
    valide = dans_la_plage(REGLAGES[i], lu.*(REGLAGES[i].champ));

  if (valide) {
    P = lu;
    calculer_coefficients();
  } else {
    parametres_usine();                        // EEPROM vierge ou abimee
  }
}

// ---- SET_CFG / GET_CFG ------------------------------------------------------------
static int8_t chercher(const char *cle) {
  for (uint8_t i = 0; i < NB_REGLAGES; i++)
    if (strcmp(cle, REGLAGES[i].cle) == 0) return i;
  return -1;
}

ResultatCfg parametres_regler(const char *cle, float valeur, bool essai_en_cours) {
  const int8_t i = chercher(cle);
  if (i < 0) return CFG_CLE_INCONNUE;
  if (essai_en_cours && !REGLAGES[i].en_essai) return CFG_FIGE;
  if (!dans_la_plage(REGLAGES[i], valeur)) return CFG_HORS_PLAGE;
  valeur = constrain(valeur, REGLAGES[i].mini, REGLAGES[i].maxi);   // ramene pile sur la borne
  P.*(REGLAGES[i].champ) = valeur;
  calculer_coefficients();
  return CFG_OK;
}

bool parametres_lire(const char *cle, float &valeur) {
  const int8_t i = chercher(cle);
  if (i < 0) return false;
  valeur = P.*(REGLAGES[i].champ);
  return true;
}

static void envoyer_paire(const char *cle, float valeur) {
  Serial.print(';');
  Serial.print(cle);
  Serial.print('=');
  Serial.print(valeur, 4);
}

void parametres_envoyer() {
  Serial.print(F("CFG"));
  for (uint8_t i = 0; i < NB_REGLAGES; i++) envoyer_paire(REGLAGES[i].cle, P.*(REGLAGES[i].champ));
  // coefficients calcules par la Mega (lecture seule, pour verification)
  envoyer_paire("K_SPD", K.spd_vers_kmh);
  envoyer_paire("C_V", K.c_v);
  envoyer_paire("C_P", K.c_p);
  envoyer_paire("C_ALPHA", K.c_alpha);
  Serial.println();
}
