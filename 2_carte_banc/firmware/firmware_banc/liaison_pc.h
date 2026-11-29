// ============================================================================
//  liaison_pc - RECUPERER les commandes de l'interface (USB, 115 200 bauds)
//  Essai      : PING, VERSION, START, PAUSE, STOP, RESET, SET_SPEED:v, SET_SLOPE:p
//  Ventilateurs : SET_FAN:AUTO | SET_FAN:ON | SET_FAN:OFF (les deux)
//                 SET_FAN:1:ON | SET_FAN:1:OFF | SET_FAN:2:ON | SET_FAN:2:OFF (un seul)
//                 (SET_VENT:1/0 garde)
//  Vue Parametres : SET_CFG:CLE=valeur, GET_CFG, SAVE_CFG, DEFAULT_CFG
//                   (SET_CFG, SAVE_CFG et DEFAULT_CFG seulement banc a l'arret)
//  Reponses : PONG, VERSION:x.y.z, OK, OK:CLE=valeur, OK:SAVED, OK:DEFAULT,
//             CFG;..., ERR:UNKNOWN, ERR:BUSY, ERR:RANGE:CLE, ERR:KEY:CLE,
//             ERR:FORMAT, ERR:EEPROM
// ============================================================================
#pragma once
#include "donnees.h"

void liaison_pc_init();
void liaison_pc_lire(Consignes &c, EtatBanc &etat, Commandes &cmd);   // en continu
