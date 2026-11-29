// ============================================================================
//  trame_data - ENVOYER la ligne DATA a l'interface, une fois par cycle
//  DATA;seq=..;t_ms=..;torque=..;speed=..;mech_power=..;temp=..;fan_in=..;
//  fan_out=..;bat_volt=..;bat_curr=..;mot_volt=..;mot_curr=..;slope=..;
//  speed_setpoint=..;v_kmh=..;v_ramp=..;u_ff=..;u_kp=..;u_ki=..;u_cmd=..;duty=..;
//  reg_lim=..;brake_pwm=..;brake_torque=..;rs485=..;faults=..;status=..
//  (v_kmh a reg_lim : regulation de vitesse, nouveau en 1.2.0)
//  Une cle sans mesure fraiche est omise (jamais remplacee par 0).
// ============================================================================
#pragma once
#include "donnees.h"

void trame_data_publier(const Consignes &c, const Mesures &m, const Commandes &cmd, EtatBanc etat);
void trame_data_remettre_a_zero();   // RESET : la sequence repart de 0
