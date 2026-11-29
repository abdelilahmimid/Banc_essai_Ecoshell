#include "frein.h"
#include "config.h"
#include "parametres.h"

// ============================================================================
//  TABLE D'ETALONNAGE DU FREIN (branche montante) : couple au frein -> courant
//  A REMPLACER par les deux lignes de la feuille « Table frein » de
//  Etalonnage_frein_hysteresis.xlsx apres les mesures sur la maquette.
//  Valeurs de depart : courbe typique Magtrol AHB-1.5 (non garantie).
//  Regles : 7 points, courant et couple STRICTEMENT croissants.
// ============================================================================
static const uint8_t TABLE_N = 7;
static const float TABLE_I_A[TABLE_N]   = { 0.000f, 0.150f, 0.200f, 0.250f, 0.300f, 0.350f, 0.400f };
static const float TABLE_MB_NM[TABLE_N] = { 0.008f, 0.210f, 0.490f, 0.860f, 1.240f, 1.580f, 1.820f };

enum ModeFrein : uint8_t { MODE_LINEAIRE = 0, MODE_TABLE = 1, MODE_COUPLE = 2 };

static ModeFrein mode = (ModeFrein)FREIN_MODE;   // revient a LINEAIRE si la table est fausse
static float alpha = 0.0f;                        // commande appliquee (apres la rampe)
static float correction = 0.0f;                   // mode 2 : ajout a l'alpha de la table

// Memoire de la mesure pour la correction (mode 2)
static float   couples[CORR_MOYENNE];             // derniers couples lus (N.m, valeur absolue)
static uint8_t nb_couples = 0, i_couple = 0;
static float   vitesses[11];                      // vitesse de l'arbre sur la derniere seconde
static uint8_t nb_vitesses = 0, i_vitesse = 0;
static uint8_t cycles_stables = 0;

static float borne(float x, float bas, float haut) {
  return x < bas ? bas : (x > haut ? haut : x);
}

// ---- Table : interpolation droite entre deux points voisins ----------------
static bool table_valide() {
  for (uint8_t k = 1; k < TABLE_N; k++)
    if (!(TABLE_I_A[k] > TABLE_I_A[k - 1]) || !(TABLE_MB_NM[k] > TABLE_MB_NM[k - 1])) return false;
  return true;
}

// Courant qui donne le couple mb (table lue de droite a gauche).
// Au-dela du dernier point : on prolonge le dernier segment (alpha_max borne ensuite).
static float courant_pour_couple(float mb) {
  if (mb <= TABLE_MB_NM[0]) return 0.0f;
  uint8_t k = 1;
  while (k < TABLE_N - 1 && mb > TABLE_MB_NM[k]) k++;
  return TABLE_I_A[k - 1] + (mb - TABLE_MB_NM[k - 1])
         * (TABLE_I_A[k] - TABLE_I_A[k - 1]) / (TABLE_MB_NM[k] - TABLE_MB_NM[k - 1]);
}

// Couple que donne le courant i (table lue de gauche a droite).
static float couple_pour_courant(float i) {
  if (i <= 0.0f) return 0.0f;
  uint8_t k = 1;
  while (k < TABLE_N - 1 && i > TABLE_I_A[k]) k++;
  return TABLE_MB_NM[k - 1] + (i - TABLE_I_A[k - 1])
         * (TABLE_MB_NM[k] - TABLE_MB_NM[k - 1]) / (TABLE_I_A[k] - TABLE_I_A[k - 1]);
}

const __FlashStringHelper *frein_texte_mode() {
  switch (mode) {
    case MODE_TABLE:  return F("TABLE");
    case MODE_COUPLE: return F("TORQUE");
    default:          return F("LIN");
  }
}

// Timer 4, mode 10 (PWM phase correcte, TOP = ICR4 = 400, sans prediviseur) = 20 kHz
// D6 (OC4A) non inverse -> transistor du haut ; D7 (OC4B) inverse -> transistor du bas.
// Ne JAMAIS utiliser digitalWrite() ni analogWrite() sur D6 et D7 apres frein_init().
void frein_init() {
  digitalWrite(PIN_FREIN_HAUT, LOW);
  digitalWrite(PIN_FREIN_BAS, LOW);
  pinMode(PIN_FREIN_HAUT, OUTPUT);
  pinMode(PIN_FREIN_BAS, OUTPUT);
  TCCR4A = 0;
  TCCR4B = 0;
  TCNT4  = 0;
  ICR4   = TIMER4_TOP;
  OCR4A  = 0;                                   // haut bloque
  OCR4B  = TIMER4_TOP;                          // bas bloque
  TCCR4A = _BV(COM4A1) | _BV(COM4B1) | _BV(COM4B0) | _BV(WGM41);
  TCCR4B = _BV(WGM43) | _BV(CS40);
  if (mode != MODE_LINEAIRE && !table_valide()) mode = MODE_LINEAIRE;   // securite
}

// Memorise le couple et la vitesse du cycle ; dit si la mesure est utilisable pour corriger
static bool mesure_stable(const Mesures &m) {
  if (!m.dyn_ok || isnan(m.couple_Nm) || fabs(m.couple_Nm) > CORR_TOR_MAX) {   // mesure absente ou absurde
    nb_couples = nb_vitesses = cycles_stables = 0;
    return false;
  }
  couples[i_couple] = fabs(m.couple_Nm);        // le signe depend du sens de montage
  i_couple = (i_couple + 1) % CORR_MOYENNE;
  if (nb_couples < CORR_MOYENNE) nb_couples++;
  vitesses[i_vitesse] = m.vitesse_rouleau_trmin;
  i_vitesse = (i_vitesse + 1) % 11;
  if (nb_vitesses < 11) nb_vitesses++;
  if (nb_vitesses < 11 || nb_couples < CORR_MOYENNE) return false;
  // vitesse il y a 1 s = la plus ancienne des 11 valeurs (celle que l'on va ecraser)
  const float accel = fabs(m.vitesse_rouleau_trmin - vitesses[i_vitesse]) / 1.0f;
  const bool stable = fabs(m.vitesse_rouleau_trmin) > CORR_V_MIN_TRMIN && accel < CORR_ACCEL_MAX;
  cycles_stables = stable ? (cycles_stables < 255 ? cycles_stables + 1 : 255) : 0;
  return cycles_stables >= CORR_CYCLES_STABLES;
}

static float couple_moyen() {
  float somme = 0.0f;
  for (uint8_t k = 0; k < nb_couples; k++) somme += couples[k];
  return nb_couples ? somme / nb_couples : 0.0f;
}

void frein_appliquer(const Consignes &c, const Mesures &m, EtatBanc etat, Commandes &cmd) {
  // 1. Le frein doit-il agir ? (vitesse et pente arrivent ensemble par « Appliquer »)
  const bool essai = (etat == RUNNING || etat == PAUSED);
  const bool actif = essai && c.vitesse_kmh > 0.0f && c.pente_pct > 0.0f;
  const float mb_voulu = actif ? K.mb_par_pourcent * c.pente_pct : 0.0f;   // N.m au frein

  // 2. Anticipation : alpha qui devrait donner ce couple
  float a_ff = 0.0f;
  if (actif) {
    if (mode == MODE_LINEAIRE) a_ff = K.c_alpha * c.pente_pct;             // comme la 1.3.0
    else a_ff = courant_pour_couple(mb_voulu) * P.r_bobine / P.u_frein;     // table
  }

  // 3. Correction par le couple mesure (mode 2), seulement a vitesse stable
  const bool stable = mesure_stable(m);
  if (!actif) correction = 0.0f;                // STOP, RESET, pente 0 : on repart de zero
  if (mode == MODE_COUPLE && actif && stable && fabs(alpha - borne(a_ff + correction, 0.0f, P.alpha_max)) < 0.01f) {
    // ecart ramene au frein : (couple voulu au DYN-200 - couple lu) x rendement / rapport
    const float mb_mesure = couple_moyen() * MONTAGE_RENDEMENT / MONTAGE_RAPPORT;
    const float ecart = mb_voulu - mb_mesure;
    const bool sature = ecart > 0.0f && a_ff + correction >= P.alpha_max;   // anti-emballement
    if (fabs(ecart) > CORR_ZONE_MORTE && !sature)
      correction = borne(correction + borne(CORR_GAIN * ecart, -CORR_PAS_MAX, CORR_PAS_MAX), -CORR_MAX, CORR_MAX);
  }

  // 4. Cible, puis rampe : au plus rampe_alpha x Ts par cycle (au STOP, retour a 0 en 2 s au plus)
  const float cible = actif ? borne(a_ff + correction, 0.0f, P.alpha_max) : 0.0f;
  alpha += borne(cible - alpha, -rampe_alpha * Ts, rampe_alpha * Ts);
  if (alpha < 0.001f) alpha = 0.0f;

  // 5. Signal : OCR4B = OCR4A + 8 donne 0,5 us de temps mort de chaque cote
  const uint16_t a = (uint16_t)(alpha * TIMER4_TOP + 0.5f);
  noInterrupts();
  if (a > 0) {
    OCR4A = a;
    OCR4B = a + TEMPS_MORT;
  } else {
    OCR4A = 0;
    OCR4B = TIMER4_TOP;
  }
  interrupts();

  // 6. Pour la regulation de vitesse et la ligne DATA
  cmd.alpha = alpha;
  cmd.brake_pwm = (uint8_t)(alpha * 255.0f + 0.5f);
  cmd.mb_voulu_Nm = mb_voulu;
  cmd.alpha_corr = correction;
  if (mode == MODE_LINEAIRE) {
    cmd.pente_frein_pct = K.c_alpha > 1e-6f ? alpha / K.c_alpha : 0.0f;     // comme la 1.3.0
  } else {
    // pente que l'alpha actuel donne vraiment d'apres la table (suit la rampe)
    const float mb_applique = couple_pour_courant(alpha * P.u_frein / P.r_bobine);
    cmd.pente_frein_pct = K.mb_par_pourcent > 1e-6f ? mb_applique / K.mb_par_pourcent : 0.0f;
  }
}
