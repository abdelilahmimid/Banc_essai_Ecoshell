// ============================================================================
//  ventilation - ventilateurs pilotes par la temperature (fig. 3g)
// ============================================================================
#pragma once
#include "donnees.h"

void ventilation_init();
void ventilation_gerer(const Mesures &m, EtatBanc etat, Commandes &cmd);
