// ============================================================================
//  sonde_temp - sonde DS18B20 sur D48, lue sans bloquer (fig. 3e)
//  Bibliotheques : OneWire et DallasTemperature (Miles Burton)
// ============================================================================
#pragma once
#include "donnees.h"

void sonde_temp_init(Mesures &m);
void sonde_temp_gerer(Mesures &m);          // a appeler a chaque tour de loop()
bool sonde_temp_fraiche(const Mesures &m);  // mesure valide de moins de 2,5 s
