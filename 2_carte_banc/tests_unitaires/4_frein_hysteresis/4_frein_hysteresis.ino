#include <Arduino.h>

#if !defined(__AVR_ATmega2560__)
#error "Choisir la carte Arduino Mega or Mega 2560 : le Timer 4 et D6/D7 du frein n'existent que sur la Mega"
#endif

#define VERSION_TEST "TEST_FREIN_1.0"

// ---- Liaisons -----------------------------------------------------------------
const uint32_t BAUD_PC  = 115200;          // USB vers le moniteur serie
const uint32_t BAUD_BUS = 19200;           // bus RS-485 (Modbus du DYN-200), 8N2

// ---- Broches de la carte du banc ---------------------------------------------
const uint8_t PIN_DE         = 4;          // ENB_L : 1 = le MAX485 emet
const uint8_t PIN_RE_N       = 5;          // ENB_R : 1 = reception coupee
const uint8_t PIN_FREIN_HAUT = 6;          // OC4A -> HI de U5 -> Q1
const uint8_t PIN_FREIN_BAS  = 7;          // OC4B -> LI de U5 -> Q2
const uint8_t PIN_VENT       = 42;         // relais K1 et K2 : tenus a 0
const uint8_t PIN_ENB_PROTO  = 49;         // OE du TXS0108 : tenu a 0

// ---- Frein (Timer 4) -----------------------------------------------------------
const uint16_t TIMER4_TOP      = 400;      // 16 MHz / (2 x 400) = 20 kHz
const uint8_t  TEMPS_MORT      = 8;        // 8 pas x 62,5 ns = 0,5 us
const float    ALPHA_MAX       = 0.95f;    // C7 (bootstrap) doit se recharger
const float    RAMPE_PAR_CYCLE = 0.05f;    // alpha change de 0,05 au plus par 100 ms

// ---- Banc (memes valeurs que Banc_vitesse_pente.xlsx) -----------------------------
const float MASSE_KG     = 115.0f;
const float GRAVITE      = 9.81f;
const float R_ROULEAU_M  = 0.078f;         // A VERIFIER : diametre mesure / 2
const float I_COURROIE   = 4.0f;           // 72 / 18 dents
const float ETA_COURROIE = 0.97f;
const float K_FREIN      = 3.75f;          // N.m par A (1,5 N.m pour 0,4 A, modele lineaire)
float r_bobine_ohm = 64.0f;                // commande R
float u_frein_V    = 24.0f;                // commande U
float c_alpha      = 0.0f;                 // alpha par % de pente, calcule

// ---- DYN-200 (memes valeurs que le firmware 1.3.0) ---------------------------
const uint8_t  ADRESSE_DYN200     = 1;
const uint16_t DELAI_REPONSE_MS   = 60;
const uint8_t  ECHECS_AVANT_PERTE = 3;
const float    ECHELLE_VITESSE    = 10.0f;
const float    VITESSE_MINI_TRMIN = 5.0f;  // en dessous : rouleau considere arrete

// ---- Cycle et balayage ------------------------------------------------------------
const uint16_t PERIODE_MS   = 100;
const uint16_t AFFICHAGE_MS = 1000;
const uint32_t STAB_MS      = 2000;        // attente apres que alpha a atteint le palier
const uint32_t MESURE_MS    = 3000;        // moyenne du couple sur chaque palier
const uint8_t  PAS_HAUT     = 18;          // 18 x 0,05 = 0,90

// ============================================================================
//  Frein a hysteresis : Timer 4 en mode 10 (PWM phase correcte, TOP = ICR4)
// ============================================================================
float    alpha = 0.0f;                     // alpha applique (apres rampe)
float    alpha_cible = 0.0f;               // alpha demande
uint16_t seuil_ecrit = 0;                  // derniere valeur ecrite dans OCR4A

void frein_init() {
  digitalWrite(PIN_FREIN_HAUT, LOW);       // les deux broches a 0 avant tout
  digitalWrite(PIN_FREIN_BAS, LOW);
  pinMode(PIN_FREIN_HAUT, OUTPUT);
  pinMode(PIN_FREIN_BAS, OUTPUT);
  TCCR4A = 0;                              // timer arrete
  TCCR4B = 0;
  TCNT4  = 0;
  ICR4   = TIMER4_TOP;                     // sommet du triangle
  OCR4A  = 0;                              // Q1 jamais allume
  OCR4B  = TIMER4_TOP;                     // Q2 jamais allume
  TCCR4A = _BV(COM4A1)                     // sortie A (D6) normale
         | _BV(COM4B1) | _BV(COM4B0)       // sortie B (D7) inversee
         | _BV(WGM41);                     // mode 10
  TCCR4B = _BV(WGM43) | _BV(CS40);         // mode 10 + horloge 16 MHz : demarrage en dernier
  seuil_ecrit = 0;
}

// Ecrit les deux seuils. Le Timer ne les prend qu'au sommet (double tampon) :
// on ecrit d'abord celui qui agrandit la pause, pour qu'un sommet tombe entre
// les deux ecritures ne donne jamais D6 = D7 = 1.
void frein_ecrire(float a_voulu) {
  const uint16_t a = (uint16_t)(a_voulu * TIMER4_TOP + 0.5f);
  noInterrupts();
  if (a == 0) {                            // frein coupe : D6 d'abord, puis D7
    OCR4A = 0;
    OCR4B = TIMER4_TOP;
  } else if (a > seuil_ecrit) {            // alpha monte : D7 d'abord
    OCR4B = a + TEMPS_MORT;
    OCR4A = a;
  } else {                                 // alpha baisse ou reste : D6 d'abord
    OCR4A = a;
    OCR4B = a + TEMPS_MORT;
  }
  interrupts();
  seuil_ecrit = a;
}

void frein_cycle() {
  float ecart = alpha_cible - alpha;
  if (ecart > RAMPE_PAR_CYCLE) ecart = RAMPE_PAR_CYCLE;
  if (ecart < -RAMPE_PAR_CYCLE) ecart = -RAMPE_PAR_CYCLE;
  alpha += ecart;
  if (alpha < 0.001f) alpha = 0.0f;
  frein_ecrire(alpha);
}

void calculer_c_alpha() {
  const float couple_par_pct = MASSE_KG * GRAVITE / 100.0f * R_ROULEAU_M / I_COURROIE;
  c_alpha = couple_par_pct / K_FREIN * r_bobine_ohm / u_frein_V;
}

// ============================================================================
//  Bus RS-485 et DYN-200 (repris de test_couple_interface 1.1, qui marche)
// ============================================================================
static uint32_t derniere_activite_us = 0;

void bus_init() {
  pinMode(PIN_DE, OUTPUT);
  pinMode(PIN_RE_N, OUTPUT);
  digitalWrite(PIN_DE, LOW);
  digitalWrite(PIN_RE_N, LOW);
  Serial1.begin(BAUD_BUS, SERIAL_8N2);
  derniere_activite_us = micros();
}

void bus_attendre_silence() {
  while (micros() - derniere_activite_us < 3000UL) {
  }
}

void bus_envoyer(const uint8_t *octets, uint8_t n) {
  digitalWrite(PIN_RE_N, HIGH);
  digitalWrite(PIN_DE, HIGH);
  delayMicroseconds(50);
  Serial1.write(octets, n);
  Serial1.flush();
  digitalWrite(PIN_DE, LOW);
  digitalWrite(PIN_RE_N, LOW);
  derniere_activite_us = micros();
}

uint8_t bus_recevoir(uint8_t *tampon, uint8_t attendu, uint16_t delai_ms) {
  uint8_t recu = 0;
  const uint32_t debut = millis();
  while (recu < attendu && millis() - debut < delai_ms) {
    if (Serial1.available()) {
      tampon[recu++] = Serial1.read();
      derniere_activite_us = micros();
    }
  }
  return recu;
}

uint16_t crc16_modbus(const uint8_t *octets, uint8_t n) {
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < n; i++) {
    crc ^= octets[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
    }
  }
  return crc;
}

bool lire_registres(uint16_t registre, uint8_t nombre, uint8_t *donnees) {
  uint8_t requete[8] = {ADRESSE_DYN200, 0x03,
                        (uint8_t)(registre >> 8), (uint8_t)(registre & 0xFF),
                        0x00, nombre, 0, 0};
  const uint16_t crc = crc16_modbus(requete, 6);
  requete[6] = crc & 0xFF;
  requete[7] = crc >> 8;
  bus_attendre_silence();
  while (Serial1.available()) Serial1.read();
  bus_envoyer(requete, sizeof(requete));
  uint8_t reponse[5 + 2 * 6];
  const uint8_t attendu = 5 + 2 * nombre;
  if (bus_recevoir(reponse, attendu, DELAI_REPONSE_MS) < attendu) return false;
  const uint16_t crc_recu = reponse[attendu - 2] | (reponse[attendu - 1] << 8);
  if (crc16_modbus(reponse, attendu - 2) != crc_recu) return false;
  if (reponse[0] != ADRESSE_DYN200 || reponse[1] != 0x03) return false;
  if (reponse[2] != 2 * nombre) return false;
  memcpy(donnees, reponse + 3, 2 * nombre);
  return true;
}

int32_t entier32(const uint8_t *o) {
  return (int32_t)(((uint32_t)o[0] << 24) | ((uint32_t)o[1] << 16) |
                   ((uint32_t)o[2] << 8) | o[3]);
}

bool    dyn_ok = false;
uint8_t echecs = ECHECS_AVANT_PERTE;
bool    decimales_lues = false;
uint8_t decimales_couple = 3;
float   couple_Nm = 0.0f;                  // TOR, arbre 1
float   vitesse_trmin = 0.0f;              // arbre 1 (rouleau)

void dyn200_lire() {
  uint8_t d[12];
  if (!decimales_lues && lire_registres(0x08, 2, d)) {
    const int32_t v = entier32(d);
    if (v >= 0 && v <= 4) decimales_couple = (uint8_t)v;
    decimales_lues = true;
  }
  dyn_ok = lire_registres(0x00, 4, d);     // couple + vitesse
  if (dyn_ok) {
    echecs = 0;
    float diviseur = 1.0f;
    for (uint8_t i = 0; i < decimales_couple; i++) diviseur *= 10.0f;
    couple_Nm     = entier32(d) / diviseur;
    vitesse_trmin = entier32(d + 4) / ECHELLE_VITESSE;
  } else if (echecs < 255) {
    echecs++;
  }
}

bool dyn200_perdu() { return echecs >= ECHECS_AVANT_PERTE; }
bool rouleau_tourne() { return !dyn200_perdu() && fabs(vitesse_trmin) >= VITESSE_MINI_TRMIN; }

// ============================================================================
//  Calculs d'etalonnage
// ============================================================================
float tor_zero = 0.0f;
bool  zero_fait = false;

float couple_frein_de(float tor) {         // N.m sur l'arbre 2
  return fabs(tor - tor_zero) * ETA_COURROIE / I_COURROIE;
}
float pente_de(float couple_frein) {       // % de pente equivalente
  return couple_frein / (MASSE_KG * GRAVITE * R_ROULEAU_M / I_COURROIE / 100.0f);
}
float puissance_frein_W() {                // couple du frein x vitesse de l'arbre 2
  const float omega2 = fabs(vitesse_trmin) * I_COURROIE * 2.0f * PI / 60.0f;
  return couple_frein_de(couple_Nm) * omega2;
}

// ============================================================================
//  Modes : manuel, mesure du zero, balayage
// ============================================================================
enum Mode : uint8_t { MANUEL, ZERO, BALAYAGE };
Mode mode = MANUEL;

uint32_t debut_mesure_ms = 0;
float    somme_tor = 0.0f, somme_vit = 0.0f;
uint16_t nb_mesures = 0;

uint8_t  palier = 0;                       // 1..(2 x PAS_HAUT - 1)
uint32_t palier_atteint_ms = 0;
bool     palier_en_mesure = false;

float alpha_du_palier(uint8_t p) {         // 1..18 en montee, 19..35 en descente
  const uint8_t k = (p <= PAS_HAUT) ? p : (uint8_t)(2 * PAS_HAUT - p);
  return k * 0.05f;
}

void arreter(const __FlashStringHelper *raison) {
  alpha_cible = 0.0f;
  if (mode != MANUEL) {
    Serial.print(F(">> Arret : "));
    Serial.println(raison);
  }
  mode = MANUEL;
}

void demarrer_mesure() {
  debut_mesure_ms = millis();
  somme_tor = 0.0f;
  somme_vit = 0.0f;
  nb_mesures = 0;
}

void accumuler() {
  if (dyn_ok) {
    somme_tor += couple_Nm;
    somme_vit += vitesse_trmin;
    nb_mesures++;
  }
}

void mode_cycle() {
  if (mode == ZERO) {
    if (!rouleau_tourne()) { arreter(F("rouleau arrete ou DYN-200 perdu pendant le zero")); return; }
    accumuler();
    if (millis() - debut_mesure_ms >= MESURE_MS && nb_mesures > 0) {
      tor_zero = somme_tor / nb_mesures;
      zero_fait = true;
      mode = MANUEL;
      Serial.print(F(">> Zero fait : TOR0 = "));
      Serial.print(tor_zero, 3);
      Serial.print(F(" N.m a "));
      Serial.print(somme_vit / nb_mesures, 1);
      Serial.println(F(" tr/min (frottements + couple residuel)"));
    }
    return;
  }

  if (mode == BALAYAGE) {
    if (!rouleau_tourne()) { arreter(F("rouleau arrete ou DYN-200 perdu : alpha ramene a 0")); return; }
    if (!palier_en_mesure) {
      if (fabs(alpha - alpha_cible) < 0.001f) {            // palier atteint par la rampe
        if (palier_atteint_ms == 0) palier_atteint_ms = millis();
        if (millis() - palier_atteint_ms >= STAB_MS) {
          palier_en_mesure = true;
          demarrer_mesure();
        }
      }
      return;
    }
    accumuler();
    if (millis() - debut_mesure_ms < MESURE_MS) return;
    if (nb_mesures > 0) {
      const float tor = somme_tor / nb_mesures;
      const float cf  = couple_frein_de(tor);
      Serial.print(F("CSV;"));
      Serial.print(palier);
      Serial.print(palier <= PAS_HAUT ? F(";montee;") : F(";descente;"));
      Serial.print(alpha, 2);
      Serial.print(';');
      Serial.print(seuil_ecrit);
      Serial.print(';');
      Serial.print(tor, 3);
      Serial.print(';');
      Serial.print(cf, 3);
      Serial.print(';');
      Serial.print(pente_de(cf), 2);
      Serial.print(';');
      Serial.print(somme_vit / nb_mesures, 1);
      Serial.print(';');
      Serial.println(alpha * u_frein_V / r_bobine_ohm, 3);
    }
    palier++;
    if (palier >= 2 * PAS_HAUT) {
      alpha_cible = 0.0f;
      mode = MANUEL;
      Serial.println(F(">> Balayage termine : alpha ramene a 0. Arrete le rouleau seulement quand alpha = 0."));
      return;
    }
    alpha_cible = alpha_du_palier(palier);
    palier_atteint_ms = 0;
    palier_en_mesure = false;
  }
}

// ============================================================================
//  Affichage
// ============================================================================
void afficher_etat() {
  Serial.print(F("alpha="));
  Serial.print(alpha, 3);
  Serial.print(F(" (cible "));
  Serial.print(alpha_cible, 3);
  Serial.print(F(") OCR4A="));
  Serial.print(OCR4A);
  Serial.print(F(" OCR4B="));
  Serial.print(OCR4B);
  Serial.print(F(" I_estime="));
  Serial.print(alpha * u_frein_V / r_bobine_ohm, 3);
  Serial.print(F(" A | "));
  if (dyn200_perdu()) {
    Serial.println(F("DYN-200 : pas de reponse (rs485 LOST)"));
    return;
  }
  Serial.print(F("TOR="));
  Serial.print(couple_Nm, 3);
  Serial.print(F(" N.m SPD="));
  Serial.print(vitesse_trmin, 1);
  Serial.print(F(" tr/min"));
  if (zero_fait) {
    const float cf = couple_frein_de(couple_Nm);
    Serial.print(F(" | frein="));
    Serial.print(cf, 3);
    Serial.print(F(" N.m pente="));
    Serial.print(pente_de(cf), 2);
    Serial.print(F(" % P="));
    Serial.print(puissance_frein_W(), 0);
    Serial.print(F(" W"));
    if (puissance_frein_W() > 70.0f) Serial.print(F(" ATTENTION > 70 W : palier court"));
  }
  Serial.println();
}

void afficher_aide() {
  Serial.println(F("--- " VERSION_TEST " : frein a hysteresis, moniteur 115200, Nouvelle ligne ---"));
  Serial.println(F("A 0.47  alpha vise (0 a 0,95)      P 3   pente en % (modele lineaire)"));
  Serial.println(F("0       frein a 0 en rampe          Z     zero (alpha 0, rouleau qui tourne)"));
  Serial.println(F("B       balayage 0,05 -> 0,90 -> 0,05 (apres Z), lignes CSV"));
  Serial.println(F("R 64    resistance bobine (ohms)    U 23.5  tension du frein (V)"));
  Serial.println(F("S       etat                        ?     aide"));
  Serial.print(F("c_alpha = "));
  Serial.print(c_alpha, 4);
  Serial.print(F(" par % (R = "));
  Serial.print(r_bobine_ohm, 1);
  Serial.print(F(" ohms, U = "));
  Serial.print(u_frein_V, 1);
  Serial.println(F(" V)"));
}

// ============================================================================
//  Commandes du moniteur serie
// ============================================================================
static char    ligne[40];
static uint8_t longueur = 0;

void avertir_si_arrete() {
  if (!dyn200_perdu() && !rouleau_tourne()) {
    Serial.println(F("ATTENTION : rouleau a l'arret. Fais-le tourner avant de changer le courant (regle Magtrol)."));
  }
}

void executer(char *texte) {
  for (char *p = texte; *p; p++) {
    *p = toupper(*p);
    if (*p == ',') *p = '.';
  }
  while (*texte == ' ') texte++;
  const char cmd = texte[0];
  const float valeur = atof(texte + 1);

  if (strcmp(texte, "PING") == 0) { Serial.println(F("PONG")); return; }
  if (strcmp(texte, "STOP") == 0 || strcmp(texte, "0") == 0) {
    arreter(F("demande de l'operateur"));
    Serial.println(F("OK : frein ramene a 0 en rampe"));
    return;
  }
  if (cmd == '?') { afficher_aide(); return; }
  if (cmd == 'S' && texte[1] == '\0') { afficher_etat(); return; }

  if (mode == BALAYAGE) {                  // toute autre commande arrete le balayage
    arreter(F("commande pendant le balayage"));
    return;
  }

  switch (cmd) {
    case 'A':
      if (valeur < 0.0f || valeur > ALPHA_MAX) { Serial.println(F("ERR : alpha entre 0 et 0,95")); return; }
      avertir_si_arrete();
      alpha_cible = valeur;
      mode = MANUEL;
      Serial.print(F("OK : alpha vise = "));
      Serial.println(alpha_cible, 3);
      return;
    case 'P':
      if (valeur < 0.0f || valeur > 7.0f) { Serial.println(F("ERR : pente entre 0 et 7 %")); return; }
      avertir_si_arrete();
      alpha_cible = min(c_alpha * valeur, ALPHA_MAX);
      mode = MANUEL;
      Serial.print(F("OK : pente "));
      Serial.print(valeur, 1);
      Serial.print(F(" % -> alpha vise = "));
      Serial.println(alpha_cible, 3);
      return;
    case 'R':
      if (valeur < 20.0f || valeur > 200.0f) { Serial.println(F("ERR : R entre 20 et 200 ohms")); return; }
      r_bobine_ohm = valeur;
      calculer_c_alpha();
      afficher_aide();
      return;
    case 'U':
      if (valeur < 12.0f || valeur > 30.0f) { Serial.println(F("ERR : U entre 12 et 30 V")); return; }
      u_frein_V = valeur;
      calculer_c_alpha();
      afficher_aide();
      return;
    case 'Z':
      if (alpha > 0.0f || alpha_cible > 0.0f) { Serial.println(F("ERR : ramene d'abord alpha a 0 (commande 0)")); return; }
      if (!rouleau_tourne()) { Serial.println(F("ERR : fais tourner le rouleau (DYN-200 > 5 tr/min) pendant le zero")); return; }
      mode = ZERO;
      demarrer_mesure();
      Serial.println(F(">> Zero en cours (3 s), garde le rouleau en rotation..."));
      return;
    case 'B':
      if (!zero_fait) { Serial.println(F("ERR : fais d'abord Z (zero)")); return; }
      if (!rouleau_tourne()) { Serial.println(F("ERR : fais tourner le rouleau a vitesse reguliere avant B")); return; }
      mode = BALAYAGE;
      palier = 1;
      alpha_cible = alpha_du_palier(palier);
      palier_atteint_ms = 0;
      palier_en_mesure = false;
      Serial.println(F(">> Balayage : environ 3 min. Tape 0 pour arreter a tout moment."));
      Serial.println(F("CSV;palier;sens;alpha;OCR4A;TOR_moyen_Nm;couple_frein_Nm;pente_equiv_pct;vitesse_trmin;I_estime_A"));
      return;
    default:
      Serial.println(F("ERR : commande inconnue (tape ? pour l'aide)"));
  }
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

// ============================================================================
void setup() {
  frein_init();                            // EN PREMIER : frein coupe
  pinMode(PIN_VENT, OUTPUT);
  digitalWrite(PIN_VENT, LOW);
  pinMode(PIN_ENB_PROTO, OUTPUT);
  digitalWrite(PIN_ENB_PROTO, LOW);

  Serial.begin(BAUD_PC);
  bus_init();
  calculer_c_alpha();
  afficher_aide();
}

void loop() {
  liaison_pc_lire();

  static uint32_t dernier_cycle_ms = 0;
  static uint32_t dernier_affichage_ms = 0;
  const uint32_t maintenant = millis();
  if (maintenant - dernier_cycle_ms < PERIODE_MS) return;
  dernier_cycle_ms = maintenant;

  dyn200_lire();
  mode_cycle();
  frein_cycle();

  if (mode != BALAYAGE && maintenant - dernier_affichage_ms >= AFFICHAGE_MS) {
    dernier_affichage_ms = maintenant;
    afficher_etat();
  }
}
