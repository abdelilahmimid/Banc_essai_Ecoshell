// ============================================================================
//  dyn200 - recuperer couple, vitesse et puissance du couplemetre DYN-200
//  Modbus RTU, adresse 1, 19 200 bauds 8N2 (bus RS-485 partage)
// ============================================================================
#pragma once
#include "donnees.h"

void dyn200_init();               // lit le nombre de decimales du couple (registre 08H)
void dyn200_lire(Mesures &m);     // registres 00H a 05H : couple, vitesse, puissance
