// Essai sur PC de parametres.cpp, ventilation.cpp et liaison_pc.cpp.
// Compilation : copier ../firmware_banc/liaison_pc.cpp en liaison_pc_test.cpp et ajouter a la fin :
//   void executer_pour_test(const char *l, Consignes &c, EtatBanc &e, Commandes &m) { char b[48]; strncpy(b, l, 47); b[47] = 0; executer(b, c, e, m); }
// puis : g++ -std=gnu++14 -I stub -I ../firmware_banc -include stub/Arduino.h test_parametres.cpp ../firmware_banc/parametres.cpp ../firmware_banc/ventilation.cpp liaison_pc_test.cpp -o test_param
// Carte avec la reprise (K2 sur D43) : meme commande avec -DVENT_DEUX_FILS=1.
// Essai sur PC de parametres.cpp, ventilation.cpp et liaison_pc.cpp (le vrai code du firmware)
#include "config.h"
#include "donnees.h"
#include "parametres.h"
#include "ventilation.h"
#include "liaison_pc.h"
#include <EEPROM.h>
#include <cstdio>
#include <cassert>

FauxSerial Serial;
FausseEEPROM EEPROM;
int broche_vent = -1;
int broche_vent2 = -1;
// bouchons
uint16_t crc16_modbus(const uint8_t *o, uint8_t n) {
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < n; i++) { crc ^= o[i]; for (int b = 0; b < 8; b++) crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1; }
  return crc;
}
bool sonde_temp_fraiche(const Mesures &m) { return m.temperature_ms != 0; }
void trame_data_remettre_a_zero() {}

static int echecs = 0;
#define VERIFIE(cond, texte) do { bool ok = (cond); printf("%s  %s\n", ok ? "OK  " : "ECHEC", texte); if (!ok) echecs++; } while (0)

// envoie une ligne de commande a liaison_pc (on contourne Serial.available en appelant executer via une ligne)
extern void executer_pour_test(const char *ligne, Consignes &c, EtatBanc &etat, Commandes &cmd);

int main() {
  // 1) EEPROM vierge -> valeurs d'usine, coefficients = ceux de la v1.0
  parametres_init();
  printf("K_SPD=%.5f  C_V=%.4f  C_P=%.4f  C_0=%.4f  C_ALPHA=%.4f  couple/alpha=%.3f\n",
         K.spd_vers_kmh, K.c_v, K.c_p, K.c_0, K.c_alpha, K.couple_frein_par_alpha);
  VERIFIE(fabs(K.spd_vers_kmh - 0.0294f) < 0.0002f, "vitesse : 0,0294 km/h par tr/min");
  VERIFIE(fabs(K.c_v - 0.5455f) < 0.003f,          "anticipation vitesse environ 0,545 V par km/h");
  VERIFIE(fabs(K.c_p - 1.98f) < 0.01f,             "anticipation pente environ 1,98 V par %");
  VERIFIE(fabs(K.c_0 - 0.05f) < 0.002f,            "courant a vide environ 0,05 V");
  VERIFIE(fabs(K.c_alpha - 0.156f) < 0.001f,       "frein : alpha environ 0,156 par %");
  VERIFIE(fabs(K.couple_frein_par_alpha - 1.406f) < 0.001f, "frein : 1,406 N.m pour alpha = 1");
  VERIFIE(P.t_critique_c == 45.0f,                 "temperature critique d'usine 45 degres");

  // 2) SET_CFG : plage, cle, etat du banc
  Consignes c; Commandes cmd; EtatBanc etat = IDLE;
  Serial.sortie.clear(); executer_pour_test("SET_CFG:MASSE_KG=100", c, etat, cmd);
  VERIFIE(Serial.sortie == "OK:MASSE_KG=100.0000\n", "SET_CFG:MASSE_KG=100 -> OK et echo");
  VERIFIE(fabs(K.c_alpha - 0.156f * 100 / 115) < 0.001f, "alpha recalcule pour 100 kg");
  Serial.sortie.clear(); executer_pour_test("set_cfg:masse_kg=300", c, etat, cmd);
  VERIFIE(Serial.sortie == "ERR:RANGE:MASSE_KG\n", "300 kg refuse (ERR:RANGE)");
  Serial.sortie.clear(); executer_pour_test("SET_CFG:V_MAX=35", c, etat, cmd);
  VERIFIE(Serial.sortie == "ERR:RANGE:V_MAX\n", "vitesse maxi 35 km/h refusee (maxi materiel 30)");
  Serial.sortie.clear(); executer_pour_test("SET_CFG:TRUC=1", c, etat, cmd);
  VERIFIE(Serial.sortie == "ERR:KEY:TRUC\n", "cle inconnue -> ERR:KEY");
  Serial.sortie.clear(); executer_pour_test("SET_CFG:KP", c, etat, cmd);
  VERIFIE(Serial.sortie == "ERR:FORMAT\n", "sans '=' -> ERR:FORMAT");
  etat = RUNNING;
  Serial.sortie.clear(); executer_pour_test("SET_CFG:KP=3", c, etat, cmd);
  VERIFIE(Serial.sortie == "ERR:BUSY\n" && P.kp == 1.97f, "pendant un essai -> ERR:BUSY, Kp inchange");
  etat = IDLE;

  // 3) plages : SET_SPEED borne par V_MAX
  executer_pour_test("SET_CFG:V_MAX=25", c, etat, cmd);
  executer_pour_test("SET_SPEED:28", c, etat, cmd);
  VERIFIE(c.vitesse_kmh == 25.0f, "SET_SPEED:28 borne a 25 km/h (V_MAX)");

  // 4) EEPROM : sauver puis relire au redemarrage
  Serial.sortie.clear(); executer_pour_test("SAVE_CFG", c, etat, cmd);
  VERIFIE(Serial.sortie == "OK:SAVED\n", "SAVE_CFG -> OK:SAVED");
  parametres_usine();
  parametres_init();
  VERIFIE(P.masse_kg == 100.0f && P.v_max == 25.0f, "apres redemarrage : 100 kg et 25 km/h relus dans l'EEPROM");
  EEPROM.octets[10] ^= 0x55;                    // un octet abime
  parametres_init();
  VERIFIE(P.masse_kg == 115.0f, "EEPROM abimee (CRC faux) -> valeurs d'usine");
  Serial.sortie.clear(); executer_pour_test("DEFAULT_CFG", c, etat, cmd);
  VERIFIE(Serial.sortie == "OK:DEFAULT\n" && P.v_max == 30.0f, "DEFAULT_CFG -> valeurs d'usine sauvees");

  // 5) GET_CFG
  Serial.sortie.clear(); executer_pour_test("GET_CFG", c, etat, cmd);
  printf("%s", Serial.sortie.c_str());
  VERIFIE(Serial.sortie.rfind("CFG;MASSE_KG=115.0000;", 0) == 0 && Serial.sortie.find(";C_ALPHA=0.1564") != std::string::npos,
          "GET_CFG -> ligne CFG avec les reglages et les coefficients");
  printf("longueur de la ligne CFG : %zu caracteres\n", Serial.sortie.size());

  // 6) ventilateurs : automatique avec ecart, manuel avec securite
  Mesures m; m.temperature_ms = 1;
  executer_pour_test("SET_CFG:T_CRITIQUE=40", c, etat, cmd);
  m.temperature_C = 39; ventilation_gerer(m, etat, cmd); VERIFIE(!cmd.vent1 && !cmd.vent2 && broche_vent == 0, "auto, 39 degres : arret");
  m.temperature_C = 40; ventilation_gerer(m, etat, cmd); VERIFIE(cmd.vent1 && cmd.vent2 && broche_vent == 1, "auto, 40 degres : marche");
  m.temperature_C = 37; ventilation_gerer(m, etat, cmd); VERIFIE(cmd.vent1 && cmd.vent2, "auto, 37 degres : reste en marche (ecart 5)");
  m.temperature_C = 34.9f; ventilation_gerer(m, etat, cmd); VERIFIE(!cmd.vent1 && !cmd.vent2, "auto, 34,9 degres : arret");
  executer_pour_test("SET_FAN:ON", c, etat, cmd);
  m.temperature_C = 20; ventilation_gerer(m, etat, cmd); VERIFIE(cmd.vent1 && cmd.vent2, "manuel marche, 20 degres : marche");
  executer_pour_test("SET_FAN:OFF", c, etat, cmd);
  ventilation_gerer(m, etat, cmd); VERIFIE(!cmd.vent1 && !cmd.vent2, "manuel arret, 20 degres : arret");
  m.temperature_C = 41; ventilation_gerer(m, etat, cmd); VERIFIE(cmd.vent1 && cmd.vent2, "manuel arret, 41 degres : marche quand meme (securite)");
  executer_pour_test("STOP", c, etat, cmd);
  VERIFIE(!cmd.vent_manuel, "STOP : retour en automatique");
  m.temperature_ms = 0; ventilation_gerer(m, etat, cmd); VERIFIE(!cmd.vent1 && !cmd.vent2, "auto sans mesure fraiche : arret");

  // 7) un ventilateur a la fois (SET_FAN:1:ON...)
  m.temperature_ms = 1; m.temperature_C = 20;
  Serial.sortie.clear(); executer_pour_test("SET_FAN:1:ON", c, etat, cmd);
  VERIFIE(Serial.sortie.find("OK") == 0 && cmd.vent_manuel && cmd.vent_force1 && !cmd.vent_force2, "SET_FAN:1:ON : manuel, ventilateur 1 seul demande");
  ventilation_gerer(m, etat, cmd);
#if VENT_DEUX_FILS
  VERIFIE(cmd.vent1 && !cmd.vent2 && broche_vent == 1 && broche_vent2 == 0, "deux fils : K1 en marche (D42), K2 a l'arret (D43)");
#else
  VERIFIE(cmd.vent1 && cmd.vent2 && broche_vent == 1, "un seul fil : D42 en marche, K1 et K2 tournent tous les deux");
#endif
  executer_pour_test("SET_FAN:2:ON", c, etat, cmd);
  executer_pour_test("SET_FAN:1:OFF", c, etat, cmd);
  ventilation_gerer(m, etat, cmd);
#if VENT_DEUX_FILS
  VERIFIE(!cmd.vent1 && cmd.vent2 && broche_vent == 0 && broche_vent2 == 1, "deux fils : K1 a l'arret, K2 en marche");
#else
  VERIFIE(cmd.vent1 && cmd.vent2 && broche_vent == 1, "un seul fil : ventilateur 2 demande, D42 reste en marche");
#endif
  executer_pour_test("SET_FAN:2:OFF", c, etat, cmd);
  ventilation_gerer(m, etat, cmd); VERIFIE(!cmd.vent1 && !cmd.vent2 && broche_vent == 0, "les deux a l'arret : D42 a 0");
  m.temperature_C = 41; ventilation_gerer(m, etat, cmd); VERIFIE(cmd.vent1 && cmd.vent2, "manuel, 41 degres : les deux en marche (securite)");
  Serial.sortie.clear(); executer_pour_test("SET_FAN:3:ON", c, etat, cmd);
  VERIFIE(Serial.sortie.find("ERR:UNKNOWN") == 0, "SET_FAN:3:ON refuse (ERR:UNKNOWN)");
  Serial.sortie.clear(); executer_pour_test("SET_FAN:1:XX", c, etat, cmd);
  VERIFIE(Serial.sortie.find("ERR:FORMAT") == 0, "SET_FAN:1:XX refuse (ERR:FORMAT)");
  executer_pour_test("SET_FAN:AUTO", c, etat, cmd);
  VERIFIE(!cmd.vent_manuel && !cmd.vent_force1 && !cmd.vent_force2, "SET_FAN:AUTO : retour en automatique");
  executer_pour_test("SET_VENT:1", c, etat, cmd); VERIFIE(cmd.vent_manuel && cmd.vent_force1 && cmd.vent_force2, "ancienne commande SET_VENT:1 = marche forcee");
  executer_pour_test("SET_VENT:0", c, etat, cmd); VERIFIE(!cmd.vent_manuel, "ancienne commande SET_VENT:0 = automatique");

  printf("%s : %d echec(s)\n", echecs ? "ECHEC" : "TOUT EST BON", echecs);
  return echecs ? 1 : 0;
}
