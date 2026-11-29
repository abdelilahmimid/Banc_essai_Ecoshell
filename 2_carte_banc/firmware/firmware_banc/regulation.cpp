#include "regulation.h"
#include "config.h"
#include "parametres.h"

// Memoires d'un cycle a l'autre
static float v_r       = 0.0f;   // consigne en rampe (km/h)
static float S         = 0.0f;   // somme des ecarts (km/h.s)
static float D_prec    = 0.0f;   // D du cycle precedent
static bool  en_marche = false;  // moteur commande au cycle precedent

static EtatRegulation R;         // ce que DATA publie

static float borne(float x, float bas, float haut) {
  return x < bas ? bas : (x > haut ? haut : x);
}

const EtatRegulation &regulation_etat() { return R; }
float regulation_consigne_rampe() { return v_r; }

// Moteur coupe : le dsPIC ouvre ses deux MOSFET (ordre 0, D = 0)
static void couper(Commandes &cmd) {
  cmd.ordre = ORDRE_ARRET;
  cmd.D_pourmille = 0;
  S = 0.0f;
  D_prec = 0.0f;
  en_marche = false;
  R.U_ff = R.U_p = R.U_i = R.U = 0.0f;
  R.limite = LIM_ARRET;
}

void regulation_calculer(const Consignes &c, const Mesures &m, EtatBanc etat, Commandes &cmd) {
  const float v = m.vitesse_rouleau_trmin * K.spd_vers_kmh;          // vitesse mesuree (km/h)
  R.v_kmh = v;

  // 1. Le moteur doit-il tourner ?
  const bool essai = (etat == RUNNING || etat == PAUSED);
  if (!essai || c.vitesse_kmh <= 0.0f || !m.U_bat_recue || m.U_bat_V < 1.0f) {
    couper(cmd);
    v_r = v;
    R.v_r = v_r;
    return;
  }

  // 2. Pas de mesure de vitesse fraiche : on ne calcule rien sur une vieille valeur.
  //    Moteur en marche : D garde, somme gelee. Moteur arrete : il ne demarre pas.
  if (!m.dyn_ok) {
    R.limite = en_marche ? LIM_SANS_MESURE : LIM_ARRET;
    return;                                   // cmd inchange
  }

  // 3. Premier cycle de marche : la rampe et la somme repartent de la situation reelle
  const bool premier_cycle = !en_marche;
  if (premier_cycle) {
    v_r = v;                                  // consigne en rampe = vitesse actuelle
    S = 0.0f;
  }

  // 4. Rampe de consigne : au plus rampe_cons x Ts par cycle
  v_r += borne(c.vitesse_kmh - v_r, -P.rampe_cons * Ts, P.rampe_cons * Ts);

  // 5. Ecart et anticipation (pente reellement appliquee par le frein a hysteresis)
  const float e = v_r - v;
  const float p_appliquee = cmd.pente_frein_pct;   // calculee par frein_appliquer (1.4.0)
  const float U_ff = K.c_v * v_r + K.c_p * p_appliquee + K.c_0;

  // 6. Somme des ecarts : seulement une fois la rampe de consigne finie
  const bool  rampe_finie = fabs(c.vitesse_kmh - v_r) < 1e-4f;
  const float S_essai = rampe_finie ? S + e * Ts : S;

  // 7. Tension demandee et bornes
  const float U_p = P.kp * e;
  const float U_i = P.ki * S_essai;
  const float U   = U_ff + U_p + U_i;
  const float U_min   = k_Umin * K.c_v * v;                       // le moteur ne freine pas fort
  const float U_max_I = K.c_v * v + P.r_moteur * P.i_mot_max;     // I = (U - c_v.v) / R <= I_max
  const float U_max_U = min(P.u_mot_max, 0.95f * m.U_bat_V);
  const float U_max   = min(U_max_U, U_max_I);
  const float U_borne = min(max(U, U_min), U_max);

  LimiteRegulation limite = LIM_AUCUNE;
  if (U_borne > U + 1e-6f)      limite = LIM_U_MIN;                                // releve
  else if (U_borne < U - 1e-6f) limite = (U_max_I < U_max_U) ? LIM_I_MAX : LIM_U_MAX;  // plafonne

  // 8. Rapport cyclique (au plus d_max)
  const float D_brut = U_borne / m.U_bat_V;
  float D_voulu = min(D_brut, P.d_max);
  if (D_brut > P.d_max) limite = LIM_D_MAX;

  // 9. Courant mesure (si le vehicule a repondu) : au-dessus de I_MOT_MAX, D ne monte plus
  const bool I_frais        = m.vehicule_ok;
  const bool courant_haut   = I_frais && m.I_mot_A >= 0.95f * P.i_mot_max;
  const bool courant_depasse = I_frais && m.I_mot_A >= P.i_mot_max;
  if (courant_depasse && D_voulu > D_prec) {
    D_voulu = D_prec;
    limite = LIM_I_MAX;
  }

  // 10. Rampe de D. Premier cycle : D part directement de la valeur calculee
  //     (rouleau deja lance : D = 0 ferait freiner le moteur d'un coup)
  if (premier_cycle) D_prec = D_voulu;
  const float D = D_prec + borne(D_voulu - D_prec, -P.rampe_d_cycle, P.rampe_d_cycle);
  const bool  rampe_a_agi = fabs(D - D_voulu) > 1e-6f;
  if (rampe_a_agi && limite == LIM_AUCUNE) limite = LIM_RAMPE_D;

  // 11. Anti-emballement : S n'avance que si rien n'a limite la commande
  if (limite == LIM_AUCUNE && !courant_haut) S = S_essai;

  D_prec = D;
  en_marche = true;
  cmd.ordre = ORDRE_MARCHE;
  cmd.D_pourmille = (uint16_t)(borne(D, 0.0f, 1.0f) * 1000.0f + 0.5f);

  R.v_r = v_r;
  R.U_ff = U_ff;
  R.U_p = U_p;
  R.U_i = P.ki * S;                           // terme integral garde (apres l'anti-emballement)
  R.U = D * m.U_bat_V;                        // tension vraiment demandee au dsPIC
  R.limite = limite;
}
