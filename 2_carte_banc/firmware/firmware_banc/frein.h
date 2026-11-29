// ============================================================================
//  frein - frein a hysteresis : la pente (fig. 8c v2, table et correction en 1.4.0)
//  pente -> couple voulu -> alpha (lineaire, table ou table + couple mesure),
//  rampe, Timer 4 a 20 kHz sur D6 (haut) et D7 (bas). Mode : FREIN_MODE (config.h)
// ============================================================================
#pragma once
#include "donnees.h"

void frein_init();                                  // a appeler en premier : frein coupe
void frein_appliquer(const Consignes &c, const Mesures &m, EtatBanc etat, Commandes &cmd);
const __FlashStringHelper *frein_texte_mode();      // LIN, TABLE ou TORQUE (ligne DATA)
