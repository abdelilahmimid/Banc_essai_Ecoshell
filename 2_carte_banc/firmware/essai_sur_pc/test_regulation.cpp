// ============================================================================
//  Essai sur PC de la regulation de vitesse (le vrai code du firmware)
//  Compiles ensemble : regulation.cpp, frein.cpp, vehicule.cpp, parametres.cpp
//  (+ trame_data.cpp en 1.2.0). Voir LISEZMOI.txt pour la ligne de compilation.
//
//  Modele du banc (meme que Simulink / doc du 09/11) :
//    moteur maxon RE 50 : E = 0,545 V par km/h, R = 0,344 ohm, 5,75 A par % de pente,
//    0,147 A a vide ; masse equivalente du banc 81 kg -> 0,0872 km/h/s par ampere
//    (tau = 7,2 s) ; batterie 48 V ; dsPIC : rampe de D de 0,02 par 100 ms et,
//    a l'ordre de marche, depart a la valeur de D recue.
//    La pente vue par le rouleau est celle que le frein applique vraiment (alpha / c_alpha).
//  Reglages : ceux de l'interface (settings.json du 12/11) sauf K_MOTEUR remis a 0,0604.
// ============================================================================
#include "config.h"
#include "donnees.h"
#include "parametres.h"
#include "regulation.h"
#include "frein.h"
#include "vehicule.h"
#ifdef V12
#include "trame_data.h"
#endif
#include <EEPROM.h>
#include <cstdio>
#include <vector>

FauxSerial Serial;
FausseEEPROM EEPROM;
int broche_vent = -1;
int broche_vent2 = -1;
volatile uint16_t TCCR4A, TCCR4B, TCNT4, ICR4, OCR4A, OCR4B;
bool sonde_temp_fraiche(const Mesures &) { return false; }

// ---- Banc simule ----------------------------------------------------------------
struct Banc {
  // vrais parametres du banc (independants de ce que l'interface a envoye)
  double KE = 0.0604 * 8.25 / (0.254 * 3.6);      // V par km/h
  double R = 0.344, A_PAR_PCT = 5.75, I0 = 0.147;
  double ACC = 3.6 * (0.0604 * 8.25 / 0.254) / 81.0;   // km/h/s par A
  double C_ALPHA = 0.156;                         // alpha par % (frein vrai)
  double U_bat = 48.0;
  double v = 0, Dap = 0, I = 0;
  bool marche = false;
  void pas(uint8_t ordre, double D_recu, double alpha, double dt) {
    if (ordre == ORDRE_MARCHE) {
      if (!marche) Dap = D_recu;                  // regle proposee pour le dsPIC
      marche = true;
      Dap += std::max(-0.2 * dt, std::min(0.2 * dt, D_recu - Dap));
      I = (Dap * U_bat - KE * v) / R;
    } else {
      marche = false; Dap = 0; I = 0;             // MOSFET ouverts
    }
    const double p = alpha / C_ALPHA;
    double a = ACC * (I - A_PAR_PCT * p - (v > 0 ? I0 : 0));
    v += a * dt;
    if (v < 0) v = 0;
  }
};
static Banc banc;
static bool vehicule_repond = true;

// ---- Bouchons du bus : le vehicule repond avec les valeurs du banc simule ---------
static uint8_t trame[10];
uint8_t xor_octets(const uint8_t *o, uint8_t n) { uint8_t x = 0; for (int i = 0; i < n; i++) x ^= o[i]; return x; }
uint16_t crc16_modbus(const uint8_t *, uint8_t) { return 0; }
void bus_attendre_silence() {}
void bus_vider_reception() {}
void bus_envoyer(const uint8_t *o, uint8_t n) { memcpy(trame, o, n); }
uint8_t bus_recevoir(uint8_t *r, uint8_t, uint16_t) {
  if (!vehicule_repond) return 0;
  const uint16_t ub = (uint16_t)(banc.U_bat * 1000), um = (uint16_t)(banc.Dap * banc.U_bat * 1000);
  const int16_t ib = (int16_t)(banc.I * banc.Dap * 1000), im = (int16_t)(banc.I * 1000);
  const uint8_t t[10] = {0xAA, (uint8_t)(ub >> 8), (uint8_t)ub, (uint8_t)(ib >> 8), (uint8_t)ib,
                         (uint8_t)(um >> 8), (uint8_t)um, (uint8_t)(im >> 8), (uint8_t)im, 0};
  memcpy(r, t, 10);
  r[9] = xor_octets(r, 9);
  return 10;
}

// ---- Un cycle de 100 ms de la Mega, dans l'ordre du .ino --------------------------
static Consignes cons;
static Mesures mes;
static Commandes com;
static EtatBanc etat = IDLE;
static bool dyn_repond = true;

static void cycle() {
  mes.dyn_ok = dyn_repond;
  mes.dyn_perdu = !dyn_repond;
  if (dyn_repond) mes.vitesse_rouleau_trmin = banc.v / K.spd_vers_kmh;
#ifdef V12
  frein_appliquer(cons, mes, etat, com);           // 1.2.0 : la pente d'abord
  regulation_calculer(cons, mes, etat, com);
#else
  regulation_calculer(cons, mes, etat, com);       // 1.1.0
  frein_appliquer(cons, mes, etat, com);
#endif
  vehicule_echanger(cons, com, mes);
#ifdef V12
  Serial.sortie.clear();
  trame_data_publier(cons, mes, com, etat);
#endif
  for (int j = 0; j < 100; j++) banc.pas(com.ordre, com.D_pourmille / 1000.0, com.alpha, 0.001);
}

static void reglages_interface() {
  parametres_usine();
  parametres_regler("K_MOTEUR", 0.0604f);   // settings.json : 0,5 (a corriger)
  parametres_regler("R_BOBINE", 60.0f);
  parametres_regler("V_MAX", 20.0f);
  parametres_regler("P_MAX", 2.5f);
  parametres_regler("U_MOT_MAX", 31.0f);
  parametres_regler("I_MOT_MAX", 6.5f);
  parametres_regler("RAMPE_CONS", 1.0f);
}

static void remise_a_zero() {
  cons = Consignes();
  etat = STOPPED; dyn_repond = true; vehicule_repond = true;
  for (int k = 0; k < 30; k++) cycle();          // moteur coupe, frein ramene a 0
  banc = Banc();
  mes = Mesures(); com = Commandes();
}

static int echecs = 0;
#define VERIFIE(cond, texte) do { bool ok_ = (cond); printf("  %s  %s\n", ok_ ? "OK   " : "ECHEC", texte); if (!ok_) echecs++; } while (0)

int main() {
  parametres_init();
#ifdef V12
  printf("=== Firmware 1.2.0 ===\n");
#else
  printf("=== Firmware 1.1.0 ===\n");
#endif

  // ---------------------------------------------------------------------------------
  printf("\n[A] Reglages d'usine (I_MOT_MAX 20 A) : 0 -> 20 km/h, puis pente 3 %% a 40 s\n");
  parametres_usine();
  remise_a_zero();
  etat = RUNNING;
  double vmax = 0, vmin = 99, Imax_A = -99;
  for (int k = 0; k <= 700; k++) {
    const double t = k * 0.1;
    cons.vitesse_kmh = 20;
    cons.pente_pct = t >= 40 ? 3 : 0;
    cycle();
    if (t < 40) vmax = std::max(vmax, banc.v); else if (t < 60) vmin = std::min(vmin, banc.v);
    Imax_A = std::max(Imax_A, banc.I);
    if (k % 100 == 0) printf("  t=%4.0f s  v=%6.2f km/h  D=%4u  I=%5.1f A  alpha=%.3f\n", t, banc.v, com.D_pourmille, banc.I, com.alpha);
  }
  printf("  maxi avant la pente %.2f km/h ; creux apres la pente %.2f km/h ; a 70 s %.2f km/h ; I maxi %.1f A\n", vmax, vmin, banc.v, Imax_A);
  VERIFIE(vmax < 20.5, "pas de depassement de plus de 0,5 km/h");
  VERIFIE(fabs(banc.v - 20) < 0.1, "20 km/h tenus avec 3 % de pente");

  // ---------------------------------------------------------------------------------
  printf("\n[B] Reglages de l'interface (I_MOT_MAX 6,5 A, rampe 1 km/h/s) : 0 -> 20 km/h,\n"
         "    pente 1 %% a 40 s, puis 2 %% a 70 s\n");
  reglages_interface();
  remise_a_zero();
  etat = RUNNING;
  double Imax_dem = 0, Imax_1 = 0, v_1 = 0;
  for (int k = 0; k <= 1000; k++) {
    const double t = k * 0.1;
    cons.vitesse_kmh = 20;
    cons.pente_pct = t >= 70 ? 2 : (t >= 40 ? 1 : 0);
    cycle();
    if (t < 40) Imax_dem = std::max(Imax_dem, banc.I);
    else if (t < 70) { Imax_1 = std::max(Imax_1, banc.I); v_1 = banc.v; }
    if (k % 100 == 0) {
#ifdef V12
      printf("  t=%4.0f s  v=%6.2f  v_r=%5.2f  D=%4u  I=%5.2f A  lim=%d\n", t, banc.v, regulation_consigne_rampe(), com.D_pourmille, banc.I, regulation_etat().limite);
#else
      printf("  t=%4.0f s  v=%6.2f  v_r=%5.2f  D=%4u  I=%5.2f A\n", t, banc.v, regulation_consigne_rampe(), com.D_pourmille, banc.I);
#endif
    }
  }
  printf("  I maxi au demarrage %.2f A ; a 1 %% : %.2f km/h, I maxi %.2f A ; a 2 %% (100 s) : %.2f km/h, I %.2f A\n", Imax_dem, v_1, Imax_1, banc.v, banc.I);
  VERIFIE(Imax_dem <= 6.5 * 1.08, "courant de demarrage sous I_MOT_MAX (+8 %)");
  VERIFIE(fabs(v_1 - 20) < 0.2, "20 km/h tenus a 1 %");
  VERIFIE(banc.I <= 6.5 * 1.08, "a 2 % (trop pour 6,5 A) : courant tenu a I_MOT_MAX");

  // ---------------------------------------------------------------------------------
  printf("\n[C] Redemarrage a la volee : STOP a 20 km/h, START 2 s plus tard (rouleau lance)\n");
  parametres_usine();
  remise_a_zero();
  etat = RUNNING; cons.vitesse_kmh = 20;
  for (int k = 0; k < 400; k++) cycle();
  etat = STOPPED; cons.vitesse_kmh = 0;          // STOP met les consignes a 0
  for (int k = 0; k < 20; k++) cycle();
  const double v_avant = banc.v;
  etat = RUNNING; cons.vitesse_kmh = 20;         // START + Appliquer
  double Imin = 0, vmin_c = 99;
  for (int k = 0; k < 50; k++) { cycle(); Imin = std::min(Imin, banc.I); vmin_c = std::min(vmin_c, banc.v); }
  printf("  vitesse au START %.2f km/h ; courant le plus negatif %.1f A ; creux %.2f km/h\n", v_avant, Imin, vmin_c);
  VERIFIE(Imin > -2.0, "pas de freinage brutal par le moteur (courant > -2 A)");

  // ---------------------------------------------------------------------------------
  printf("\n[D] DYN-200 muet au START pendant 3 s, puis 1 s muet a 20 km/h\n");
  parametres_usine();
  remise_a_zero();
  etat = RUNNING; cons.vitesse_kmh = 20;
  dyn_repond = false;
  for (int k = 0; k < 30; k++) cycle();
  printf("  apres 3 s sans mesure : ordre=%u D=%u v=%.2f km/h\n", com.ordre, com.D_pourmille, banc.v);
  VERIFIE(com.ordre == ORDRE_ARRET && banc.v < 0.01, "le moteur ne demarre pas sans mesure de vitesse");
  dyn_repond = true;
  for (int k = 0; k < 400; k++) cycle();
  const uint16_t D_avant = com.D_pourmille;
  dyn_repond = false;
  uint16_t D_min = 1000, D_max = 0;
  for (int k = 0; k < 10; k++) { cycle(); D_min = std::min(D_min, com.D_pourmille); D_max = std::max(D_max, com.D_pourmille); }
  dyn_repond = true;
  printf("  D avant %u ; pendant la perte %u a %u ; v %.2f km/h\n", D_avant, D_min, D_max, banc.v);
  VERIFIE(D_min == D_avant && D_max == D_avant, "D garde pendant la perte de mesure");

  // ---------------------------------------------------------------------------------
  printf("\n[E] Danger : K_MOTEUR = 0,5 (valeur actuelle de settings.json), vrai moteur 0,0604\n");
  reglages_interface();
  parametres_regler("K_MOTEUR", 0.5f);
  remise_a_zero();
  etat = RUNNING; cons.vitesse_kmh = 5;
  double vmax_e = 0;
  for (int k = 0; k <= 600; k++) {
    cycle();
    vmax_e = std::max(vmax_e, banc.v);
    if (k % 100 == 0) printf("  t=%4.0f s  consigne 5 km/h  v=%6.2f km/h  D=%4u  I=%5.2f A\n", k * 0.1, banc.v, com.D_pourmille, banc.I);
  }
  printf("  vitesse maxi %.1f km/h pour 5 km/h demandes\n", vmax_e);

  // ---------------------------------------------------------------------------------
  printf("\n[G] Information : vitesse ET pente 1 %% envoyees ensemble au depart (I_MOT_MAX 6,5 A)\n");
  reglages_interface();
  remise_a_zero();
  etat = RUNNING; cons.vitesse_kmh = 20; cons.pente_pct = 1;
  for (int k = 1; k <= 1200; k++) {
    cycle();
    if (k % 300 == 0) printf("  t=%4.0f s  v=%6.2f km/h  I=%5.2f A\n", k * 0.1, banc.v, banc.I);
  }

#ifdef V12
  // ---------------------------------------------------------------------------------
  printf("\n[F] Ligne DATA (1.2.0) a 20 km/h, 1 %% (pente mise une fois les 20 km/h atteints)\n");
  reglages_interface();
  remise_a_zero();
  etat = RUNNING; cons.vitesse_kmh = 20;
  for (int k = 0; k < 400; k++) cycle();
  cons.pente_pct = 1;
  for (int k = 0; k < 300; k++) cycle();
  printf("  %s", Serial.sortie.c_str());
  VERIFIE(Serial.sortie.find(";reg_lim=NONE") != std::string::npos, "reg_lim=NONE en regime etabli");
  VERIFIE(Serial.sortie.size() < 480, "ligne DATA de moins de 480 caracteres (42 ms a 115 200 bauds)");
  printf("  longueur : %zu caracteres\n", Serial.sortie.size());
#endif

  printf("\n%s (%d echec(s))\n", echecs ? "DES ESSAIS ECHOUENT" : "TOUS LES ESSAIS PASSENT", echecs);
  return echecs ? 1 : 0;
}
