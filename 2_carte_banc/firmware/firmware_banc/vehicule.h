// ============================================================================
//  vehicule - un seul echange par cycle avec la carte du vehicule (dsPIC)
//  ENVOI       : trame 0x55 (consigne, ordre, D en pour mille)
//  RECUPERATION : reponse 0xAA (U_bat, I_bat, U_mot, I_mot)
// ============================================================================
#pragma once
#include "donnees.h"

void vehicule_echanger(const Consignes &c, const Commandes &cmd, Mesures &m);
