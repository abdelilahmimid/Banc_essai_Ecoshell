#include "dyn200.h"
#include "bus_rs485.h"
#include "config.h"

static uint8_t decimales_couple = 3;
static uint8_t echecs = ECHECS_AVANT_PERTE;

// Lecture de 'nombre' registres a partir de 'registre' (fonction 03H)
static bool lire_registres(uint16_t registre, uint8_t nombre, uint8_t *donnees) {
  uint8_t requete[8] = {ADRESSE_DYN200, 0x03,
                        (uint8_t)(registre >> 8), (uint8_t)(registre & 0xFF),
                        0x00, nombre, 0, 0};
  const uint16_t crc = crc16_modbus(requete, 6);
  requete[6] = crc & 0xFF;
  requete[7] = crc >> 8;

  bus_attendre_silence();
  bus_vider_reception();
  bus_envoyer(requete, sizeof(requete));

  uint8_t reponse[5 + 2 * 6];
  const uint8_t attendu = 5 + 2 * nombre;
  if (bus_recevoir(reponse, attendu, DELAI_REPONSE_DYN200_MS) < attendu) return false;
  const uint16_t crc_recu = reponse[attendu - 2] | (reponse[attendu - 1] << 8);
  if (crc16_modbus(reponse, attendu - 2) != crc_recu) return false;
  if (reponse[0] != ADRESSE_DYN200 || reponse[1] != 0x03) return false;
  if (reponse[2] != 2 * nombre) return false;
  memcpy(donnees, reponse + 3, 2 * nombre);
  return true;
}

static int32_t entier32(const uint8_t *o) {
  return (int32_t)(((uint32_t)o[0] << 24) | ((uint32_t)o[1] << 16) |
                   ((uint32_t)o[2] << 8) | o[3]);
}

static float puissance_de_dix(uint8_t n) {
  float p = 1.0f;
  while (n--) p *= 10.0f;
  return p;
}

void dyn200_init() {
  uint8_t donnees[4];
  for (uint8_t essai = 0; essai < 3; essai++) {
    if (lire_registres(0x08, 2, donnees)) {
      const int32_t valeur = entier32(donnees);
      if (valeur >= 0 && valeur <= 4) decimales_couple = (uint8_t)valeur;
      return;
    }
    delay(20);                              // au demarrage seulement
  }
}

void dyn200_lire(Mesures &m) {
  uint8_t d[12];
  m.dyn_ok = lire_registres(0x00, 6, d);
  if (m.dyn_ok) {
    echecs = 0;
    m.couple_Nm             = entier32(d) / puissance_de_dix(decimales_couple);
    m.vitesse_rouleau_trmin = entier32(d + 4) / ECHELLE_VITESSE;
    m.puissance_W           = entier32(d + 8) / ECHELLE_PUISSANCE;
  } else if (echecs < 255) {
    echecs++;                               // les dernieres valeurs sont gardees
  }
  m.dyn_perdu = echecs >= ECHECS_AVANT_PERTE;
}
