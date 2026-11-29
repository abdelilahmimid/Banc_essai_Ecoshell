#include <Arduino.h>
#include <EEPROM.h>
#include <OneWire.h>
#include <DallasTemperature.h>

#if !defined(__AVR_ATmega2560__)
#error "Choisir Outils > Type de carte > Arduino Mega or Mega 2560 (ce test utilise D42 et D48)."
#endif

#define VERSION_TEST "TEST_VENT_AUTO_1.0"

// ---- Liaison PC ---------------------------------------------------------------
const uint32_t BAUD_PC    = 115200;
const uint16_t PERIODE_MS = 100;           // une trame DATA toutes les 100 ms
const uint16_t DIAG_DEMARRAGE_MS = 1000;   // diagnostic affiche 1 s apres le demarrage

// ---- Broches de la carte du banc (memes que le firmware) -------------------------
const uint8_t PIN_FREIN_MECA = 3;          // J5 "+" (FREIN), capteur Reed vers GND
const uint8_t PIN_DE         = 4;          // MAX485 : n'emet pas
const uint8_t PIN_RE_N       = 5;          // MAX485 : reception coupee
const uint8_t PIN_FREIN_HAUT = 6;          // frein a hysteresis coupe
const uint8_t PIN_FREIN_BAS  = 7;
const uint8_t PIN_VENT       = 42;         // relais K1 et K2 (un seul fil sur la carte)
const uint8_t PIN_VENT2      = 43;         // relais K2 seulement apres la reprise R5 -> D43
const uint8_t PIN_TEMP       = 48;         // sonde DS18B20 (1-Wire), J8 broche 2
const uint8_t PIN_ENB_PROTO  = 49;         // TXS0108 desactive

#define VENT_DEUX_FILS 0                   // 0 = carte telle quelle (D42 pour K1 et K2)

// ---- Capteur Reed du frein mecanique -------------------------------------------
const bool     CAPTEUR_NO     = true;      // contact ferme quand l'aimant est la
const uint16_t ANTI_REBOND_MS = 20;

// ---- Sonde de temperature (memes valeurs que le firmware) ------------------------
const uint16_t TEMP_CONVERSION_MS  = 800;  // 750 ms maxi en 12 bits + marge
const uint16_t TEMP_FRAICHE_MS     = 2500; // au-dela, la mesure est trop vieille
const uint8_t  TEMP_REPETITIONS_85 = 3;    // 85,0 lu 3 fois de suite -> sonde bloquee
const float    VENT_SEUIL_USINE_C  = 45.0f;

// ---- Seuils du diagnostic de la ligne 1-Wire -------------------------------------
// La Mega lit chaque bit environ 13 us apres l'avoir lance (3 us a 0, puis 10 us) :
// la ligne doit etre remontee a 5 V bien avant.
const float REMONTEE_BONNE_US = 3.0f;
const float REMONTEE_LIMITE_US = 8.0f;

// ---- Constantes des coefficients (GET_CFG, comme le firmware) --------------------
const float I_VIDE_MOTEUR_A = 0.147f;
const float GRAVITE         = 9.81f;

// ============================================================================
//  Etat du test
// ============================================================================
enum EtatBanc : uint8_t { IDLE, RUNNING, PAUSED, STOPPED };
enum EtatSonde : uint8_t { SONDE_ABSENTE, SONDE_BLOQUEE_85, SONDE_OK };

EtatBanc etat = IDLE;
float    consigne_vitesse_kmh = 0.0f;
float    consigne_pente_pct   = 0.0f;
uint32_t sequence = 0;

bool vent1 = false, vent2 = false;         // relais K1 / K2 : etat reel
bool vent_manuel = false;
bool vent_force1 = false, vent_force2 = false;

EtatSonde sonde = SONDE_ABSENTE;
float     temperature_C = 0.0f;
uint32_t  temperature_ms = 0;

bool     frein_serre = false;
bool     derniere_lecture = false;
uint32_t instant_front_ms = 0;

// Diagnostic
bool     eeprom_valide = false;            // reglages enregistres par l'interface ?
uint8_t  nb_sondes = 0;
uint16_t lectures_ok = 0, lectures_ratees = 0, lectures_85 = 0, recherches_ratees = 0;
bool     ligne_repos_haute = false;
float    remontee_us = -1.0f;              // -1 : la ligne ne remonte pas
bool     diag_demarrage_fait = false;

// ============================================================================
//  Reglages de la vue Parametres (meme table et meme EEPROM que le firmware 1.4.0)
// ============================================================================
struct Parametres {
  float masse_kg, r_roue_m, i_pignons, k_moteur, r_moteur;
  float r_rouleau_m, i_courroie;
  float k_frein, r_bobine, u_frein;
  float t_critique_c, t_ecart_c;
  float kp, ki, rampe_cons, rampe_d_cycle;
  float v_max, p_max, u_mot_max, i_mot_max, d_max, alpha_max;
};

struct Coefficients {
  float spd_vers_kmh, c_v, c_p, c_0, c_alpha;
};

Parametres   P;
Coefficients K;

struct Reglage {
  const char *cle;
  float Parametres::*champ;
  float mini, maxi, usine;
};

static const Reglage REGLAGES[] = {
  {"MASSE_KG",    &Parametres::masse_kg,      40.0f,  250.0f,  115.0f},
  {"R_ROUE_M",    &Parametres::r_roue_m,      0.10f,  0.40f,   0.254f},
  {"I_PIGNONS",   &Parametres::i_pignons,     1.0f,   30.0f,   8.25f},
  {"K_MOTEUR",    &Parametres::k_moteur,      0.005f, 0.5f,    0.0604f},
  {"R_MOTEUR",    &Parametres::r_moteur,      0.01f,  5.0f,    0.344f},
  {"R_ROULEAU_M", &Parametres::r_rouleau_m,   0.03f,  0.15f,   0.078f},
  {"I_COURROIE",  &Parametres::i_courroie,    1.0f,   10.0f,   4.0f},
  {"K_FREIN",     &Parametres::k_frein,       0.5f,   20.0f,   3.75f},
  {"R_BOBINE",    &Parametres::r_bobine,      20.0f,  200.0f,  64.0f},
  {"U_FREIN",     &Parametres::u_frein,       12.0f,  30.0f,   24.0f},
  {"T_CRITIQUE",  &Parametres::t_critique_c,  10.0f,  95.0f,   VENT_SEUIL_USINE_C},
  {"T_ECART",     &Parametres::t_ecart_c,     1.0f,   20.0f,   5.0f},
  {"KP",          &Parametres::kp,            0.0f,   20.0f,   1.97f},
  {"KI",          &Parametres::ki,            0.0f,   10.0f,   0.272f},
  {"RAMPE_CONS",  &Parametres::rampe_cons,    0.1f,   5.0f,    1.0f},
  {"RAMPE_D",     &Parametres::rampe_d_cycle, 0.005f, 0.2f,    0.02f},
  {"V_MAX",       &Parametres::v_max,         1.0f,   30.0f,   30.0f},
  {"P_MAX",       &Parametres::p_max,         0.0f,   6.0f,    6.0f},
  {"U_MOT_MAX",   &Parametres::u_mot_max,     1.0f,   36.0f,   36.0f},
  {"I_MOT_MAX",   &Parametres::i_mot_max,     1.0f,   20.0f,   20.0f},
  {"D_MAX",       &Parametres::d_max,         0.05f,  0.95f,   0.95f},
  {"ALPHA_MAX",   &Parametres::alpha_max,     0.0f,   0.95f,   0.95f},
};
static const uint8_t NB_REGLAGES = sizeof(REGLAGES) / sizeof(REGLAGES[0]);

uint16_t crc16_modbus(const uint8_t *octets, uint16_t n) {
  uint16_t crc = 0xFFFF;
  for (uint16_t i = 0; i < n; i++) {
    crc ^= octets[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
    }
  }
  return crc;
}

static void calculer_coefficients() {
  const float force_par_pourcent = P.masse_kg * GRAVITE / 100.0f;
  K.spd_vers_kmh = 2.0f * PI * P.r_rouleau_m * 60.0f / 1000.0f;
  K.c_v = P.k_moteur * P.i_pignons / (P.r_roue_m * 3.6f);
  K.c_p = force_par_pourcent * P.r_roue_m / P.i_pignons / P.k_moteur * P.r_moteur;
  K.c_0 = I_VIDE_MOTEUR_A * P.r_moteur;
  K.c_alpha = force_par_pourcent * P.r_rouleau_m / P.i_courroie / P.k_frein
            * P.r_bobine / P.u_frein;
}

void parametres_usine() {
  for (uint8_t i = 0; i < NB_REGLAGES; i++) P.*(REGLAGES[i].champ) = REGLAGES[i].usine;
  calculer_coefficients();
}

struct Entete {
  uint16_t magique;
  uint8_t  version;
  uint8_t  taille;
};
static const uint16_t EEPROM_MAGIQUE = 0xBA2C;
static const uint8_t  EEPROM_VERSION = 1;
static const int      ADR_ENTETE     = 0;
static const int      ADR_REGLAGES   = sizeof(Entete);
static const int      ADR_CRC        = sizeof(Entete) + sizeof(Parametres);

bool parametres_sauver() {
  const Entete e = {EEPROM_MAGIQUE, EEPROM_VERSION, (uint8_t)sizeof(Parametres)};
  EEPROM.put(ADR_ENTETE, e);
  EEPROM.put(ADR_REGLAGES, P);
  const uint16_t crc = crc16_modbus((const uint8_t *)&P, sizeof(Parametres));
  EEPROM.put(ADR_CRC, crc);
  Parametres relu;
  EEPROM.get(ADR_REGLAGES, relu);
  const bool ok = memcmp(&relu, &P, sizeof(Parametres)) == 0;
  if (ok) eeprom_valide = true;
  return ok;
}

static bool dans_la_plage(const Reglage &r, float v) {
  return !isnan(v) && v >= r.mini && v <= r.maxi;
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

  eeprom_valide = valide;
  if (valide) {
    P = lu;
    calculer_coefficients();
  } else {
    parametres_usine();                    // EEPROM vierge : valeurs d'usine
  }
}

static int8_t chercher(const char *cle) {
  for (uint8_t i = 0; i < NB_REGLAGES; i++)
    if (strcmp(cle, REGLAGES[i].cle) == 0) return i;
  return -1;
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
  envoyer_paire("K_SPD", K.spd_vers_kmh);
  envoyer_paire("C_V", K.c_v);
  envoyer_paire("C_P", K.c_p);
  envoyer_paire("C_ALPHA", K.c_alpha);
  Serial.println();
}

// ============================================================================
//  Sonde DS18B20 (meme logique que sonde_temp.cpp du firmware) + compteurs
// ============================================================================
OneWire bus_un_fil(PIN_TEMP);
DallasTemperature sondes(&bus_un_fil);
DeviceAddress adresse;
uint32_t debut_conversion_ms = 0;
uint8_t  repetitions85 = 0;

static void chercher_sonde() {
  sondes.begin();
  nb_sondes = sondes.getDeviceCount();
  if (sondes.getAddress(adresse, 0)) {
    sondes.setResolution(adresse, 12);     // 0,0625 degre
    if (sonde == SONDE_ABSENTE) sonde = SONDE_OK;
  } else {
    sonde = SONDE_ABSENTE;
    if (recherches_ratees < 65535) recherches_ratees++;
  }
}

static void lancer_conversion() {
  sondes.requestTemperatures();            // non bloquant (setWaitForConversion(false))
  debut_conversion_ms = millis();
}

void sonde_init() {
  sondes.setWaitForConversion(false);
  chercher_sonde();
  lancer_conversion();
}

void sonde_gerer() {
  if (millis() - debut_conversion_ms < TEMP_CONVERSION_MS) return;

  if (sonde != SONDE_ABSENTE) {
    const float lecture = sondes.getTempC(adresse);
    if (lecture < -55.0f) {                // -127 : sonde perdue ou lecture fausse (CRC)
      if (lectures_ratees < 65535) lectures_ratees++;
      sonde = SONDE_ABSENTE;
      repetitions85 = 0;
    } else if (lecture == 85.0f &&
               !(temperature_ms != 0 && fabs(temperature_C - 85.0f) < 5.0f)) {
      if (lectures_85 < 65535) lectures_85++;
      if (repetitions85 < 255) repetitions85++;
      if (repetitions85 >= TEMP_REPETITIONS_85) sonde = SONDE_BLOQUEE_85;
    } else {
      if (lectures_ok < 65535) lectures_ok++;
      temperature_C = lecture;
      temperature_ms = millis();
      repetitions85 = 0;
      sonde = SONDE_OK;
    }
  }

  if (sonde == SONDE_ABSENTE) chercher_sonde();
  lancer_conversion();
}

bool sonde_fraiche() {
  return sonde == SONDE_OK && temperature_ms != 0 &&
         millis() - temperature_ms <= TEMP_FRAICHE_MS;
}

// ---- Mesure electrique de la ligne 1-Wire (D48) ---------------------------------
// La ligne est tiree a 0 pendant 15 us puis relachee : seule R25 (4,7 kohm) la remonte.
// Le Timer 1 (16 MHz) mesure le temps jusqu'a ce que la Mega la lise a 1.
// Avec D9 (TVS SMBJ6.0A, plusieurs nF) ce temps devient trop long pour le 1-Wire.
static float mesurer_une_remontee_us() {
  const uint8_t masque = digitalPinToBitMask(PIN_TEMP);
  const uint8_t port = digitalPinToPort(PIN_TEMP);
  volatile uint8_t *reg_entree = portInputRegister(port);
  volatile uint8_t *reg_mode = portModeRegister(port);
  volatile uint8_t *reg_sortie = portOutputRegister(port);
  const uint8_t sauve_a = TCCR1A, sauve_b = TCCR1B;
  uint16_t cycles = 0;
  bool remontee = false;

  noInterrupts();
  TCCR1A = 0;
  TCCR1B = _BV(CS10);                      // Timer 1 a 16 MHz (1 pas = 62,5 ns)
  *reg_sortie &= ~masque;
  *reg_mode |= masque;                     // ligne tiree a 0
  delayMicroseconds(15);
  TCNT1 = 0;
  *reg_mode &= ~masque;                    // ligne relachee, sans tirage interne
  while (TCNT1 < 16000) {                  // 1 ms maxi
    if (*reg_entree & masque) {
      cycles = TCNT1;
      remontee = true;
      break;
    }
  }
  TCCR1A = sauve_a;
  TCCR1B = sauve_b;
  interrupts();
  return remontee ? cycles / 16.0f : -1.0f;
}

void mesurer_ligne_1wire() {
  pinMode(PIN_TEMP, INPUT);                // au repos, sans tirage interne
  delay(2);
  ligne_repos_haute = digitalRead(PIN_TEMP) == HIGH;
  remontee_us = 0.0f;
  for (uint8_t i = 0; i < 3; i++) {        // on garde la plus lente des 3
    const float t = mesurer_une_remontee_us();
    if (t < 0.0f) {
      remontee_us = -1.0f;
      break;
    }
    if (t > remontee_us) remontee_us = t;
    delay(1);
  }
}

// ============================================================================
//  Ventilateurs (meme logique que ventilation.cpp du firmware)
// ============================================================================
void ventilation_gerer() {
  const bool fraiche  = sonde_fraiche();
  const bool critique = fraiche && temperature_C >= P.t_critique_c;

  if (vent_manuel) {
    vent1 = vent_force1 || critique;
    vent2 = vent_force2 || critique;
  } else {
    bool marche = vent1 || vent2;
    if (!fraiche) {
      marche = false;                      // pas de mesure fiable : arret
    } else if (critique) {
      marche = true;
    } else if (temperature_C < P.t_critique_c - P.t_ecart_c) {
      marche = false;
    }
    vent1 = marche;
    vent2 = marche;
  }

#if VENT_DEUX_FILS
  digitalWrite(PIN_VENT, vent1 ? HIGH : LOW);
  digitalWrite(PIN_VENT2, vent2 ? HIGH : LOW);
#else
  const bool fil = vent1 || vent2;
  vent1 = fil;
  vent2 = fil;
  digitalWrite(PIN_VENT, fil ? HIGH : LOW);
#endif
}

// ============================================================================
//  Diagnostic (moniteur serie) : lignes commencant par "# "
// ============================================================================
static void diag_debut(uint8_t numero) {
  Serial.print(F("# "));
  Serial.print(numero);
  Serial.print(F(". "));
}

void diag_afficher() {
  Serial.println(F("# ===== DIAGNOSTIC VENTILATION AUTOMATIQUE (" VERSION_TEST ") ====="));

  diag_debut(1);
  Serial.println(F("La sonde et les bobines de K1/K2 sont sur le 5 V de la carte : 24 V sur J1 obligatoire."));

  diag_debut(2);
  Serial.print(F("Ligne 1-Wire (J8 broche 2 -> D48) au repos : "));
  if (ligne_repos_haute) {
    Serial.println(F("5 V -> OK"));
  } else {
    Serial.println(F("0 V -> BLOQUEE"));
    Serial.println(F("#    causes : 24 V absent, fil jaune sur la mauvaise borne, court-circuit, D9 soudee a l'envers"));
  }

  diag_debut(3);
  Serial.print(F("Remontee de la ligne apres un bit : "));
  if (remontee_us < 0.0f) {
    Serial.println(F("la ligne ne remonte pas en 1 ms -> BLOQUEE (voir point 2)"));
  } else {
    Serial.print(remontee_us, 1);
    Serial.print(F(" us -> "));
    if (remontee_us <= REMONTEE_BONNE_US) {
      Serial.println(F("OK"));
    } else if (remontee_us <= REMONTEE_LIMITE_US) {
      Serial.println(F("LIMITE (lectures ratees possibles)"));
    } else {
      Serial.println(F("TROP LENTE"));
    }
    if (remontee_us > REMONTEE_BONNE_US) {
      Serial.println(F("#    la Mega lit chaque bit 13 us apres son debut : retirer D9 (TVS SMBJ6.0A, plusieurs nF)"));
    }
  }

  diag_debut(4);
  Serial.print(F("Sondes trouvees sur le bus : "));
  Serial.print(nb_sondes);
  if (nb_sondes > 0 && sonde != SONDE_ABSENTE) {
    Serial.print(F(" (adresse"));
    for (uint8_t i = 0; i < 8; i++) {
      Serial.print(' ');
      if (adresse[i] < 16) Serial.print('0');
      Serial.print(adresse[i], HEX);
    }
    Serial.print(')');
  }
  Serial.println(nb_sondes == 0 ? F(" -> AUCUNE (voir points 1 a 3, cablage de J8)") : F(""));

  diag_debut(5);
  Serial.print(F("Lectures : "));
  Serial.print(lectures_ok);
  Serial.print(F(" bonnes, "));
  Serial.print(lectures_ratees);
  Serial.print(F(" ratees (-127), "));
  Serial.print(lectures_85);
  Serial.print(F(" a 85 C, sonde introuvable "));
  Serial.print(recherches_ratees);
  Serial.println(F(" fois"));

  diag_debut(6);
  Serial.print(F("Temperature : "));
  if (sonde_fraiche()) {
    Serial.print(temperature_C, 1);
    Serial.print(F(" C (mesure d'il y a "));
    Serial.print((millis() - temperature_ms) / 1000.0f, 1);
    Serial.println(F(" s)"));
  } else if (sonde == SONDE_BLOQUEE_85) {
    Serial.println(F("bloquee a 85 C (sonde non initialisee) -> PAS DE MESURE FIABLE"));
  } else {
    Serial.println(F("aucune mesure recente -> PAS DE MESURE FIABLE"));
  }

  diag_debut(7);
  Serial.print(F("Reglages de la Mega : "));
  Serial.println(eeprom_valide ? F("enregistres par l'interface (EEPROM)")
                               : F("EEPROM vierge -> valeurs d'usine (rien recu de l'interface)"));
  Serial.print(F("#    consigne T_CRITIQUE = "));
  Serial.print(P.t_critique_c, 1);
  Serial.print(F(" C, hysteresis T_ECART = "));
  Serial.print(P.t_ecart_c, 1);
  Serial.print(F(" C : marche a partir de "));
  Serial.print(P.t_critique_c, 1);
  Serial.print(F(" C, arret sous "));
  Serial.print(P.t_critique_c - P.t_ecart_c, 1);
  Serial.println(F(" C"));

  diag_debut(8);
  Serial.println(vent_manuel ? F("Mode : MANUEL") : F("Mode : AUTOMATIQUE"));

  diag_debut(9);
  Serial.print(F("Decision : "));
  const bool fraiche = sonde_fraiche();
  if (vent_manuel) {
    Serial.print(vent_force1 || vent_force2 ? F("MARCHE demandee par l'operateur")
                                            : F("ARRET demande par l'operateur"));
    if (fraiche && temperature_C >= P.t_critique_c) {
      Serial.print(F(" (marche forcee : temperature au-dessus de la consigne)"));
    }
    Serial.println();
  } else if (!fraiche) {
    Serial.println(F("ARRET : pas de mesure fiable de la sonde (securite du mode automatique)"));
  } else if (temperature_C >= P.t_critique_c) {
    Serial.println(F("MARCHE : la temperature atteint la consigne"));
  } else if (temperature_C < P.t_critique_c - P.t_ecart_c) {
    Serial.print(F("ARRET : la temperature ("));
    Serial.print(temperature_C, 1);
    Serial.print(F(" C) est sous la consigne moins l'hysteresis ("));
    Serial.print(P.t_critique_c - P.t_ecart_c, 1);
    Serial.println(F(" C)"));
    Serial.println(F("#    pour tester : Parametres > Consigne sous la temperature de la salle > Enregistrer et envoyer"));
  } else {
    Serial.print(F("entre arret et marche : etat garde ("));
    Serial.print(vent1 ? F("MARCHE") : F("ARRET"));
    Serial.println(')');
  }

  diag_debut(10);
  Serial.print(F("Sortie D42 = "));
  Serial.print(digitalRead(PIN_VENT));
  Serial.println(digitalRead(PIN_VENT) ? F(" : relais K1 et K2 colles, ventilateurs en marche")
                                       : F(" : relais K1 et K2 au repos, ventilateurs arretes"));
  Serial.println(F("# ==========================================================="));
}

// ============================================================================
//  Frein mecanique : capteur Reed sur D3 (J5)
// ============================================================================
bool aimant_lu() {
  const bool contact_ferme = (digitalRead(PIN_FREIN_MECA) == LOW);
  return CAPTEUR_NO ? contact_ferme : !contact_ferme;
}

void frein_meca_init() {
  pinMode(PIN_FREIN_MECA, INPUT_PULLUP);
  delay(2);
  frein_serre = aimant_lu();
  derniere_lecture = frein_serre;
}

void frein_meca_lire() {
  const bool lecture = aimant_lu();
  if (lecture != derniere_lecture) {
    derniere_lecture = lecture;
    instant_front_ms = millis();
  }
  if (lecture != frein_serre && millis() - instant_front_ms >= ANTI_REBOND_MS) {
    frein_serre = lecture;
  }
}

// ============================================================================
//  Liaison avec l'interface (USB)
// ============================================================================
static char    ligne[48];
static uint8_t longueur = 0;

static float borne(float x, float bas, float haut) {
  return x < bas ? bas : (x > haut ? haut : x);
}

static bool banc_a_l_arret() {
  return etat == IDLE || etat == STOPPED;
}

static void ventilateurs_en_automatique() {
  vent_manuel = false;
  vent_force1 = false;
  vent_force2 = false;
}

static void regler(char *texte) {
  char *egal = strchr(texte, '=');
  if (egal == nullptr) {
    Serial.println(F("ERR:FORMAT"));
    return;
  }
  if (!banc_a_l_arret()) {
    Serial.println(F("ERR:BUSY"));
    return;
  }
  *egal = '\0';
  const char *cle = texte;
  char *fin;
  const float valeur = strtod(egal + 1, &fin);
  const int8_t i = chercher(cle);
  if (i < 0) {
    Serial.print(F("ERR:KEY:"));
    Serial.println(cle);
    return;
  }
  if (fin == egal + 1 || !dans_la_plage(REGLAGES[i], valeur)) {
    Serial.print(F("ERR:RANGE:"));
    Serial.println(cle);
    return;
  }
  P.*(REGLAGES[i].champ) = valeur;
  calculer_coefficients();
  Serial.print(F("OK:"));
  Serial.print(cle);
  Serial.print('=');
  Serial.println(valeur, 4);
}

void executer(char *texte) {
  for (char *p = texte; *p; p++) *p = toupper(*p);

  if (strcmp(texte, "PING") == 0) {
    Serial.println(F("PONG"));
    return;
  }
  if (strcmp(texte, "VERSION") == 0) {
    Serial.println(F("VERSION:" VERSION_TEST));
    return;
  }
  if (strcmp(texte, "DIAG") == 0) {
    mesurer_ligne_1wire();
    diag_afficher();
    return;
  }
  if (strncmp(texte, "SET_CFG:", 8) == 0) {
    regler(texte + 8);
    return;
  }
  if (strcmp(texte, "GET_CFG") == 0) {
    parametres_envoyer();
    return;
  }
  if (strcmp(texte, "SAVE_CFG") == 0) {
    if (!banc_a_l_arret())          Serial.println(F("ERR:BUSY"));
    else if (parametres_sauver())   Serial.println(F("OK:SAVED"));
    else                            Serial.println(F("ERR:EEPROM"));
    return;
  }
  if (strcmp(texte, "DEFAULT_CFG") == 0) {
    if (!banc_a_l_arret()) {
      Serial.println(F("ERR:BUSY"));
      return;
    }
    parametres_usine();
    Serial.println(parametres_sauver() ? F("OK:DEFAULT") : F("ERR:EEPROM"));
    return;
  }

  if (strcmp(texte, "START") == 0) {
    etat = RUNNING;
  } else if (strcmp(texte, "PAUSE") == 0) {
    etat = PAUSED;
  } else if (strcmp(texte, "STOP") == 0) {
    etat = STOPPED;
    consigne_vitesse_kmh = 0.0f;
    consigne_pente_pct = 0.0f;
    ventilateurs_en_automatique();
  } else if (strcmp(texte, "RESET") == 0) {
    etat = IDLE;
    consigne_vitesse_kmh = 0.0f;
    consigne_pente_pct = 0.0f;
    ventilateurs_en_automatique();
    sequence = 0;
  } else if (strncmp(texte, "SET_SPEED:", 10) == 0) {
    consigne_vitesse_kmh = borne(atof(texte + 10), 0.0f, P.v_max);
  } else if (strncmp(texte, "SET_SLOPE:", 10) == 0) {
    consigne_pente_pct = borne(atof(texte + 10), 0.0f, P.p_max);
  } else if (strcmp(texte, "SET_FAN:AUTO") == 0) {
    ventilateurs_en_automatique();
  } else if (strcmp(texte, "SET_FAN:ON") == 0) {
    vent_manuel = true;
    vent_force1 = true;
    vent_force2 = true;
  } else if (strcmp(texte, "SET_FAN:OFF") == 0) {
    vent_manuel = true;
    vent_force1 = false;
    vent_force2 = false;
  } else if (strncmp(texte, "SET_FAN:", 8) == 0 && (texte[8] == '1' || texte[8] == '2')
             && texte[9] == ':') {
    const bool marche = strcmp(texte + 10, "ON") == 0;
    if (!marche && strcmp(texte + 10, "OFF") != 0) {
      Serial.println(F("ERR:FORMAT"));
      return;
    }
    if (!vent_manuel) {
      vent_force1 = vent1;
      vent_force2 = vent2;
    }
    vent_manuel = true;
    if (texte[8] == '1') {
      vent_force1 = marche;
    } else {
      vent_force2 = marche;
    }
  } else {
    Serial.println(F("ERR:UNKNOWN"));
    return;
  }
  Serial.println(F("OK"));
}

void liaison_pc_lire() {
  while (Serial.available() > 0) {
    const char car = (char)Serial.read();
    if (car == '\r') continue;
    if (car == '\n') {
      ligne[longueur] = '\0';
      if (longueur > 0) executer(ligne);
      longueur = 0;
    } else if (longueur < sizeof(ligne) - 1) {
      ligne[longueur++] = car;
    }
  }
}

const __FlashStringHelper *texte_etat() {
  switch (etat) {
    case RUNNING: return F("RUNNING");
    case PAUSED:  return F("PAUSED");
    case STOPPED: return F("STOPPED");
    default:      return F("IDLE");
  }
}

void trame_data_publier() {
  Serial.print(F("DATA;seq="));
  Serial.print(sequence++);
  Serial.print(F(";t_ms="));
  Serial.print(millis());

  if (sonde == SONDE_ABSENTE) {
    Serial.print(F(";temp=-127.0"));
  } else if (sonde == SONDE_BLOQUEE_85) {
    Serial.print(F(";temp=85.0"));
  } else if (sonde_fraiche()) {
    Serial.print(F(";temp="));
    Serial.print(temperature_C, 1);
  }

  Serial.print(F(";fan_in="));
  Serial.print(vent1 ? 1 : 0);
  Serial.print(F(";fan_out="));
  Serial.print(vent2 ? 1 : 0);
  Serial.print(F(";fan_mode="));
  Serial.print(vent_manuel ? F("MANUAL") : F("AUTO"));
  Serial.print(F(";brake_contact="));
  Serial.print(frein_serre ? 1 : 0);

  Serial.print(F(";slope="));
  Serial.print(consigne_pente_pct, 1);
  Serial.print(F(";speed_setpoint="));
  Serial.print(consigne_vitesse_kmh, 1);
  Serial.print(F(";brake_pwm=0;brake_torque=0.000"));
  Serial.print(F(";faults="));
  Serial.print(sonde == SONDE_OK ? F("NONE") : F("TEMP_PROBE"));
  Serial.print(F(";status="));
  Serial.println(texte_etat());
}

// ============================================================================
void setup() {
  pinMode(PIN_FREIN_HAUT, OUTPUT);
  pinMode(PIN_FREIN_BAS, OUTPUT);
  digitalWrite(PIN_FREIN_HAUT, LOW);
  digitalWrite(PIN_FREIN_BAS, LOW);
  pinMode(PIN_VENT, OUTPUT);
  digitalWrite(PIN_VENT, LOW);
#if VENT_DEUX_FILS
  pinMode(PIN_VENT2, OUTPUT);
  digitalWrite(PIN_VENT2, LOW);
#endif
  pinMode(PIN_ENB_PROTO, OUTPUT);
  digitalWrite(PIN_ENB_PROTO, LOW);
  pinMode(PIN_DE, OUTPUT);
  pinMode(PIN_RE_N, OUTPUT);
  digitalWrite(PIN_DE, LOW);
  digitalWrite(PIN_RE_N, HIGH);

  parametres_init();
  Serial.begin(BAUD_PC);
  frein_meca_init();
  mesurer_ligne_1wire();                   // avant toute transaction sur le bus
  sonde_init();
  Serial.println(F("READY"));
}

void loop() {
  liaison_pc_lire();
  sonde_gerer();
  frein_meca_lire();

  // Diagnostic du demarrage, apres la premiere conversion de la sonde
  // (l'interface vide ces lignes avant son PING).
  if (!diag_demarrage_fait && millis() >= DIAG_DEMARRAGE_MS) {
    diag_demarrage_fait = true;
    ventilation_gerer();
    diag_afficher();
  }

  static uint32_t dernier_cycle_ms = 0;
  const uint32_t maintenant = millis();
  if (maintenant - dernier_cycle_ms < PERIODE_MS) return;
  dernier_cycle_ms = maintenant;

  ventilation_gerer();
  trame_data_publier();
}
