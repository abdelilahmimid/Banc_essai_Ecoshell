// ============================================================================
//  Essai sur PC du frein 1.4.0 (le vrai frein.cpp) sur la maquette simulee :
//  variateur a vitesse constante, DYN-200 accouple au frein (rapport 1).
//  Frein simule : courbe Magtrol AHB-1.5 (branche montante), bobine froide 64 ohm
//  ou chaude 83 ohm, frottements 0,02 N.m, bruit de mesure +/- 0,01 N.m.
//  Compilation (depuis essai_sur_pc), une fois par mode :
//    g++ -std=gnu++14 -DFREIN_MODE=2 -I stub -I ../firmware_banc -include stub/Arduino.h
//        test_frein.cpp ../firmware_banc/frein.cpp ../firmware_banc/parametres.cpp -o test_frein
// ============================================================================
#include "config.h"
#include "donnees.h"
#include "parametres.h"
#include "frein.h"
#include <EEPROM.h>
#include <cstdio>

FauxSerial Serial;
FausseEEPROM EEPROM;
int broche_vent = -1;
int broche_vent2 = -1;
volatile uint16_t TCCR4A, TCCR4B, TCNT4, ICR4, OCR4A, OCR4B;
uint16_t crc16_modbus(const uint8_t *, uint8_t) { return 0; }

// ---- Maquette simulee ----------------------------------------------------------
static const double I_M[7]  = {0, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40};
static const double MB_M[7] = {0.00777, 0.21, 0.49, 0.86, 1.24, 1.58, 1.82};
static double magtrol(double i) {
  if (i <= 0) return 0.00777;
  for (int k = 1; k < 7; k++) if (i <= I_M[k] || k == 6)
    return MB_M[k-1] + (i - I_M[k-1]) * (MB_M[k] - MB_M[k-1]) / (I_M[k] - I_M[k-1]);
  return MB_M[6];
}
struct Maquette {
  double R_vraie = 64.0, U_vraie = 24.0, vitesse = 300.0, couple_inertie = 0.0;
  double frein(double alpha) const { return magtrol(alpha * U_vraie / R_vraie); }   // N.m au frein
};
static Maquette maq;
static Consignes cons;
static Mesures mes;
static Commandes com;
static EtatBanc etat = IDLE;
static unsigned graine = 1;
static double bruit() { graine = graine * 1103515245u + 12345u; return ((int)((graine >> 16) % 2001) - 1000) / 1000.0 * 0.01; }

static double cycle() {                         // un cycle de 100 ms, comme le .ino
  const double mb = maq.frein(com.alpha);       // couple du cycle precedent (alpha deja applique)
  mes.dyn_ok = true;
  mes.couple_Nm = -(mb * MONTAGE_RAPPORT / MONTAGE_RENDEMENT + 0.02 + maq.couple_inertie + bruit());
  mes.vitesse_rouleau_trmin = maq.vitesse;
  frein_appliquer(cons, mes, etat, com);
  return mb;
}

static int echecs = 0;
#define VERIFIE(cond, texte) do { bool ok_ = (cond); printf("  %s  %s\n", ok_ ? "OK   " : "ECHEC", texte); if (!ok_) echecs++; } while (0)

int main() {
  parametres_init();
  frein_init();
  printf("=== Frein 1.4.0, mode %s, montage rapport %.2f rendement %.2f ===\n",
         reinterpret_cast<const char *>(frein_texte_mode()), MONTAGE_RAPPORT, MONTAGE_RENDEMENT);
  etat = RUNNING; cons.vitesse_kmh = 5;

  printf("\n[A] Bobine froide (64 ohm) : pentes 1 a 6 %%, 15 s chacune\n");
  double err_froid = 0;
  for (int p = 1; p <= 6; p++) {
    cons.pente_pct = p;
    double mb = 0; for (int k = 0; k < 150; k++) mb = cycle();
    const double voulu = K.mb_par_pourcent * p;
    // mode COUPLE : c'est le couple LU (frein + frottements 0,02 N.m) qui doit valoir le voulu
    const double lu = mb * MONTAGE_RAPPORT / MONTAGE_RENDEMENT + 0.02;             // N.m au DYN-200
    const double vu = FREIN_MODE == 2 ? lu * MONTAGE_RENDEMENT / MONTAGE_RAPPORT : mb;  // ramene au frein
    printf("  %d %%  voulu %.3f N.m  frein %.3f N.m  lu au DYN-200 %.3f N.m  (%+.0f %%)  alpha %.3f  corr %+.3f\n",
           p, voulu, mb, lu, (vu / voulu - 1) * 100, com.alpha, com.alpha_corr);
    err_froid = std::max(err_froid, fabs(vu / voulu - 1));
  }
#if FREIN_MODE == 0
  VERIFIE(fabs(com.alpha - 0.939) < 0.002, "mode LIN : alpha = 0,156 x 6 = 0,939 (comme la 1.3.0)");
#else
  VERIFIE(err_froid < 0.05, "a froid, couple a moins de 5 % du voulu sur 1 a 6 %");
#endif

  printf("\n[B] Bobine chaude (83 ohm) : 3 %% pendant 30 s\n");
  maq.R_vraie = 83.0; cons.pente_pct = 3;
  double mb5 = 0, mb30 = 0, t_ok = -1;
  const double voulu3 = K.mb_par_pourcent * 3;
  for (int k = 1; k <= 300; k++) {
    const double mb = cycle(); if (k == 50) mb5 = mb; if (k == 300) mb30 = mb;
    if (t_ok < 0 && fabs((mb + 0.02 * MONTAGE_RENDEMENT / MONTAGE_RAPPORT) / voulu3 - 1) < 0.03) t_ok = k * 0.1;
  }
  printf("  voulu %.3f  frein apres 5 s %.3f  apres 30 s %.3f N.m  alpha %.3f  corr %+.3f  (a 3 %% pres apres %.1f s)\n",
         voulu3, mb5, mb30, com.alpha, com.alpha_corr, t_ok);
#if FREIN_MODE == 2
  VERIFIE(fabs((mb30 + 0.02 * MONTAGE_RENDEMENT / MONTAGE_RAPPORT) / voulu3 - 1) < 0.03, "mode COUPLE : la correction rattrape la bobine chaude (a 3 % pres)");
  VERIFIE(com.alpha_corr > 0.1, "correction positive (bobine plus resistante)");
#else
  VERIFIE(mb30 < 0.8 * voulu3, "sans correction, la bobine chaude donne nettement moins de couple");
#endif

  printf("\n[C] Changement de vitesse 300 -> 600 tr/min en 10 s (volant : +0,3 N.m pendant la rampe)\n");
  const double corr_avant = com.alpha_corr;
  maq.couple_inertie = 0.3;
  for (int k = 0; k < 100; k++) { maq.vitesse = 300 + 3 * k; cycle(); }
  printf("  correction avant %+.3f, apres la rampe %+.3f\n", corr_avant, com.alpha_corr);
  VERIFIE(fabs(com.alpha_corr - corr_avant) < 0.005, "correction gelee pendant le changement de vitesse");
  maq.couple_inertie = 0.0;

  printf("\n[D] DYN-200 muet 2 s\n");
  const double corr_d = com.alpha_corr;
  for (int k = 0; k < 20; k++) { mes.dyn_ok = false; frein_appliquer(cons, mes, etat, com); }
  VERIFIE(fabs(com.alpha_corr - corr_d) < 1e-6, "pas de correction sans mesure fraiche");

  printf("\n[E] STOP\n");
  etat = STOPPED; cons = Consignes();
  for (int k = 0; k < 20; k++) cycle();
  printf("  alpha %.3f  corr %+.3f  apres 2 s\n", com.alpha, com.alpha_corr);
  VERIFIE(com.alpha == 0.0f && com.alpha_corr == 0.0f, "frein a 0 et correction remise a zero en 2 s");

  printf("\n[G] Valeur absurde du DYN-200 (99 N.m) pendant un cycle, a 3 %%\n");
  {
    etat = RUNNING; cons.vitesse_kmh = 5; cons.pente_pct = 3; maq.vitesse = 300; maq.R_vraie = 64;
    for (int k = 0; k < 100; k++) cycle();
    const double c0 = com.alpha_corr;
    mes.dyn_ok = true; mes.couple_Nm = 99.0; mes.vitesse_rouleau_trmin = 300;
    frein_appliquer(cons, mes, etat, com);
    printf("  correction avant %+.4f, apres %+.4f\n", c0, com.alpha_corr);
    VERIFIE(fabs(com.alpha_corr - c0) < 1e-6, "valeur absurde rejetee");
    etat = STOPPED; cons = Consignes(); for (int k = 0; k < 20; k++) cycle();
  }

  printf("\n[F] Arbre arrete (variateur coupe), pente 3 %%\n");
  etat = RUNNING; cons.vitesse_kmh = 5; cons.pente_pct = 3; maq.vitesse = 0; maq.R_vraie = 64;
  for (int k = 0; k < 100; k++) cycle();
  printf("  corr %+.3f\n", com.alpha_corr);
  VERIFIE(fabs(com.alpha_corr) < 1e-6, "pas de correction quand l'arbre ne tourne pas");

  printf("\n%s (%d echec(s))\n", echecs ? "ECHEC" : "TOUT EST OK", echecs);
  return echecs;
}
