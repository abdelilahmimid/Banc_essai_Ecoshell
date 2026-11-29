// ============================================================================
//  regulation - regulation de vitesse en boucle fermee (fig. 8a v3)
//  rampe de consigne + anticipation + PI, U borne, D = U / U_bat, rampe de D
//
//  Nouveau en 1.2.0 :
//   - pas de calcul sur une vieille mesure : DYN-200 non lu pendant le cycle
//     -> D garde, somme gelee (et le moteur ne demarre jamais sans mesure)
//   - depart sans a-coup : au premier cycle de marche, D part de la valeur
//     calculee (rouleau deja lance : pas de freinage brutal par le moteur)
//   - limite de courant reelle : U <= c_v x v + R x I_max (I_MOT_MAX agit)
//     et D ne monte plus si le courant mesure atteint I_MOT_MAX
//   - anticipation de la pente sur la pente VRAIMENT appliquee par le frein
//     (alpha / c_alpha) : le frein monte en rampe, l'anticipation le suit
//   - les grandeurs internes du PI sont publiees dans DATA (reglage du PI)
// ============================================================================
#pragma once
#include "donnees.h"

// Ce qui a limite la commande pendant le cycle (cle reg_lim de DATA)
enum LimiteRegulation : uint8_t {
  LIM_ARRET,         // moteur coupe (pas d'essai, consigne 0, U_bat jamais recue)
  LIM_AUCUNE,        // le PI commande librement
  LIM_SANS_MESURE,   // DYN-200 non lu : D garde, somme gelee
  LIM_U_MIN,         // U releve a U_min (le moteur ne freine pas fort)
  LIM_U_MAX,         // U plafonne par U_MOT_MAX ou 0,95 x U_bat
  LIM_I_MAX,         // U plafonne pour rester sous I_MOT_MAX (modele ou mesure)
  LIM_D_MAX,         // D plafonne par D_MAX
  LIM_RAMPE_D        // D suit sa rampe (RAMPE_D par cycle)
};

// Grandeurs internes du dernier cycle, pour la trame DATA
struct EtatRegulation {
  float v_kmh = 0.0f;     // vitesse mesuree (km/h)
  float v_r   = 0.0f;     // consigne en rampe (km/h)
  float U_ff  = 0.0f;     // anticipation (V)
  float U_p   = 0.0f;     // terme proportionnel Kp x e (V)
  float U_i   = 0.0f;     // terme integral Ki x S (V)
  float U     = 0.0f;     // tension demandee apres les bornes (V)
  LimiteRegulation limite = LIM_ARRET;
};

// A appeler APRES frein_appliquer() : l'anticipation lit cmd.alpha.
void  regulation_calculer(const Consignes &c, const Mesures &m, EtatBanc etat, Commandes &cmd);
const EtatRegulation &regulation_etat();
float regulation_consigne_rampe();   // v_r, pour le debogage
