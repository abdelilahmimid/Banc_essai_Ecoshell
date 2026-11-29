#include "vehicule.h"
#include "bus_rs485.h"
#include "config.h"

// Trame 0x55 : [0] 0x55 | [1-2] vitesse x 10 | [3-4] 0 | [5] ordre | [6-7] D en pour mille
//              | [8] 0 | [9] XOR des octets 0 a 8   (champs de 2 octets : poids fort en premier)
// Reponse 0xAA : [1-2] U_bat mV | [3-4] I_bat mA (signe) | [5-6] U_mot mV | [7-8] I_mot mA (signe) | [9] XOR
void vehicule_echanger(const Consignes &c, const Commandes &cmd, Mesures &m) {
  uint8_t t[LONGUEUR_TRAME];
  const uint16_t v10 = (uint16_t)(c.vitesse_kmh * 10.0f + 0.5f);
  t[0] = ENTETE_BANC;
  t[1] = v10 >> 8;
  t[2] = v10 & 0xFF;
  t[3] = 0;
  t[4] = 0;
  t[5] = cmd.ordre;
  t[6] = cmd.D_pourmille >> 8;
  t[7] = cmd.D_pourmille & 0xFF;
  t[8] = 0;
  t[9] = xor_octets(t, LONGUEUR_TRAME - 1);

  bus_attendre_silence();
  bus_vider_reception();
  bus_envoyer(t, LONGUEUR_TRAME);

  uint8_t r[LONGUEUR_TRAME];
  const uint8_t recu = bus_recevoir(r, LONGUEUR_TRAME, DELAI_REPONSE_VEHICULE_MS);
  m.vehicule_ok = recu == LONGUEUR_TRAME && r[0] == ENTETE_VEHICULE &&
                  xor_octets(r, LONGUEUR_TRAME - 1) == r[LONGUEUR_TRAME - 1];
  if (!m.vehicule_ok) return;               // dernieres valeurs gardees, cles omises dans DATA

  m.U_bat_V = (uint16_t)((r[1] << 8) | r[2]) / 1000.0f;
  m.I_bat_A = (int16_t)((r[3] << 8) | r[4]) / 1000.0f;
  m.U_mot_V = (uint16_t)((r[5] << 8) | r[6]) / 1000.0f;
  m.I_mot_A = (int16_t)((r[7] << 8) | r[8]) / 1000.0f;
  m.U_bat_recue = true;
}
