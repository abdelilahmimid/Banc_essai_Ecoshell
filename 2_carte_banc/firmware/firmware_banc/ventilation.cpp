#include "ventilation.h"
#include "sonde_temp.h"
#include "parametres.h"
#include "config.h"

void ventilation_init() {
  pinMode(PIN_VENT, OUTPUT);
  digitalWrite(PIN_VENT, LOW);                // arretes au demarrage
#if VENT_DEUX_FILS
  pinMode(PIN_VENT2, OUTPUT);
  digitalWrite(PIN_VENT2, LOW);
#endif
}

// Automatique : les deux ventilateurs ensemble, d'apres la sonde du disque.
// Manuel : l'operateur commande chaque ventilateur (SET_FAN:1:ON, SET_FAN:2:OFF...).
// Carte telle quelle (VENT_DEUX_FILS 0) : un seul fil D42 pour K1 et K2, donc les
// deux tournent des que l'un des deux est demande.
void ventilation_gerer(const Mesures &m, EtatBanc etat, Commandes &cmd) {
  (void)etat;                                 // le STOP repasse en automatique (liaison_pc)
  const bool fraiche  = sonde_temp_fraiche(m);
  const bool critique = fraiche && m.temperature_C >= P.t_critique_c;

  if (cmd.vent_manuel) {
    // manuel : l'operateur decide, mais au-dessus de la temperature critique
    // les ventilateurs tournent quand meme (securite)
    cmd.vent1 = cmd.vent_force1 || critique;
    cmd.vent2 = cmd.vent_force2 || critique;
  } else {
    bool marche = cmd.vent1 || cmd.vent2;     // etat precedent (en automatique, les deux sont egaux)
    if (!fraiche) {
      marche = false;                         // pas de mesure fiable
    } else if (m.temperature_C > P.t_critique_c) {
      marche = true;                          // automatique : marche au-dessus de la consigne
    } else if (m.temperature_C < P.t_critique_c) {
      marche = false;                         // arret des que la temperature repasse dessous
    }                                         // pile sur la consigne : on ne change rien
    cmd.vent1 = marche;
    cmd.vent2 = marche;
  }

#if VENT_DEUX_FILS
  digitalWrite(PIN_VENT, cmd.vent1 ? HIGH : LOW);
  digitalWrite(PIN_VENT2, cmd.vent2 ? HIGH : LOW);
#else
  const bool fil = cmd.vent1 || cmd.vent2;    // un seul fil : les deux relais suivent D42
  cmd.vent1 = fil;                            // etat publie = etat reel des relais
  cmd.vent2 = fil;
  digitalWrite(PIN_VENT, fil ? HIGH : LOW);
#endif
}
