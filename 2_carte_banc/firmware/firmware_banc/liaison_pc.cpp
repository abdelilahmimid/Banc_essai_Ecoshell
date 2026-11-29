#include "liaison_pc.h"
#include "trame_data.h"
#include "parametres.h"
#include "config.h"

static char    ligne[48];
static uint8_t longueur = 0;
static uint32_t derniere_commande_ms = 0;   // chien de garde du PC (1.4.2)

static float borne(float x, float bas, float haut) {
  return x < bas ? bas : (x > haut ? haut : x);
}

void liaison_pc_init() {
  Serial.begin(BAUD_PC);
}

// Les reglages de la vue Parametres ne changent que banc a l'arret.
static bool banc_a_l_arret(EtatBanc etat) {
  return etat == IDLE || etat == STOPPED;
}

// SET_CFG:CLE=valeur
static void regler(char *texte, EtatBanc etat) {
  char *egal = strchr(texte, '=');
  if (egal == nullptr) {
    Serial.println(F("ERR:FORMAT"));
    return;
  }
  *egal = '\0';
  const char *cle = texte;
  char *fin;
  const float valeur = strtod(egal + 1, &fin);
  if (fin == egal + 1) {
    Serial.print(F("ERR:RANGE:"));
    Serial.println(cle);
    return;
  }
  // Essai en cours : regulation, ventilation et limites seulement (en RAM ; l'EEPROM
  // est ecrite par SAVE_CFG, banc a l'arret, car l'ecrire bloque la Mega ~0,3 s).
  switch (parametres_regler(cle, valeur, !banc_a_l_arret(etat))) {
    case CFG_OK:
      Serial.print(F("OK:"));
      Serial.print(cle);
      Serial.print('=');
      Serial.println(valeur, 4);                // l'interface compare avec ce qu'elle a envoye
      break;
    case CFG_HORS_PLAGE:
      Serial.print(F("ERR:RANGE:"));
      Serial.println(cle);
      break;
    case CFG_FIGE:
      Serial.println(F("ERR:BUSY"));          // constante physique : seulement banc a l'arret
      break;
    default:
      Serial.print(F("ERR:KEY:"));
      Serial.println(cle);
      break;
  }
}

static void executer(char *texte, Consignes &c, EtatBanc &etat, Commandes &cmd) {
  for (char *p = texte; *p; p++) *p = toupper(*p);

  if (strcmp(texte, "PING") == 0) {
    Serial.println(F("PONG"));
    return;
  }
  if (strcmp(texte, "VERSION") == 0) {
    Serial.println(F("VERSION:" FIRMWARE_VERSION));
    return;
  }
  if (strncmp(texte, "SET_CFG:", 8) == 0) {
    regler(texte + 8, etat);
    return;
  }
  if (strcmp(texte, "GET_CFG") == 0) {
    parametres_envoyer();
    return;
  }
  if (strcmp(texte, "SAVE_CFG") == 0) {
    if (!banc_a_l_arret(etat))      Serial.println(F("ERR:BUSY"));
    else if (parametres_sauver())   Serial.println(F("OK:SAVED"));
    else                            Serial.println(F("ERR:EEPROM"));
    return;
  }
  if (strcmp(texte, "DEFAULT_CFG") == 0) {
    if (!banc_a_l_arret(etat)) {
      Serial.println(F("ERR:BUSY"));
      return;
    }
    parametres_usine();
    Serial.println(parametres_sauver() ? F("OK:DEFAULT") : F("ERR:EEPROM"));
    return;
  }

  if (strcmp(texte, "START") == 0) {
    derniere_commande_ms = millis();
    etat = RUNNING;                            // nouvel essai, ou reprise apres une pause
  } else if (strcmp(texte, "PAUSE") == 0) {
    etat = PAUSED;                             // moteur et frein continuent ; l'interface fige l'enregistrement
  } else if (strcmp(texte, "STOP") == 0) {
    etat = STOPPED;                            // moteur coupe, frein ramene a 0 en rampe
    c.vitesse_kmh = 0.0f;
    c.pente_pct = 0.0f;
    cmd.vent_manuel = false;                   // ventilateurs : retour en automatique
    cmd.vent_force1 = false;
    cmd.vent_force2 = false;
  } else if (strcmp(texte, "RESET") == 0) {
    etat = IDLE;
    c.vitesse_kmh = 0.0f;
    c.pente_pct = 0.0f;
    cmd.vent_manuel = false;
    cmd.vent_force1 = false;
    cmd.vent_force2 = false;
    trame_data_remettre_a_zero();
  } else if (strncmp(texte, "SET_SPEED:", 10) == 0) {
    c.vitesse_kmh = borne(atof(texte + 10), 0.0f, P.v_max);
  } else if (strncmp(texte, "SET_SLOPE:", 10) == 0) {
    c.pente_pct = borne(atof(texte + 10), 0.0f, P.p_max);
  } else if (strcmp(texte, "SET_FAN:AUTO") == 0) {
    cmd.vent_manuel = false;
    cmd.vent_force1 = false;
    cmd.vent_force2 = false;
  } else if (strcmp(texte, "SET_FAN:ON") == 0) {
    cmd.vent_manuel = true;                    // les deux ventilateurs en marche
    cmd.vent_force1 = true;
    cmd.vent_force2 = true;
  } else if (strcmp(texte, "SET_FAN:OFF") == 0) {
    cmd.vent_manuel = true;                    // manuel arrete (sauf au-dessus de la temperature critique)
    cmd.vent_force1 = false;
    cmd.vent_force2 = false;
  } else if (strncmp(texte, "SET_FAN:", 8) == 0 && (texte[8] == '1' || texte[8] == '2')
             && texte[9] == ':') {
    // un ventilateur : SET_FAN:1:ON, SET_FAN:1:OFF, SET_FAN:2:ON, SET_FAN:2:OFF
    const bool marche = strcmp(texte + 10, "ON") == 0;
    if (!marche && strcmp(texte + 10, "OFF") != 0) {
      Serial.println(F("ERR:FORMAT"));
      return;
    }
    if (!cmd.vent_manuel) {                    // passage en manuel : l'autre garde son etat
      cmd.vent_force1 = cmd.vent1;
      cmd.vent_force2 = cmd.vent2;
    }
    cmd.vent_manuel = true;
    if (texte[8] == '1') {
      cmd.vent_force1 = marche;
    } else {
      cmd.vent_force2 = marche;
    }
  } else if (strncmp(texte, "SET_VENT:", 9) == 0) {
    // ancienne commande, gardee : 1 = marche forcee, 0 = retour en automatique
    cmd.vent_manuel = atoi(texte + 9) == 1;
    cmd.vent_force1 = cmd.vent_manuel;
    cmd.vent_force2 = cmd.vent_manuel;
  } else {
    Serial.println(F("ERR:UNKNOWN"));
    return;
  }
  Serial.println(F("OK"));
}

void liaison_pc_lire(Consignes &c, EtatBanc &etat, Commandes &cmd) {
  while (Serial.available() > 0) {
    const char car = (char)Serial.read();
    if (car == '\r') continue;
    if (car == '\n') {
      ligne[longueur] = '\0';
      if (longueur > 0) {
        derniere_commande_ms = millis();     // toute ligne du PC prouve qu'il est la
        executer(ligne, c, etat, cmd);
      }
      longueur = 0;
    } else if (longueur < sizeof(ligne) - 1) {
      ligne[longueur++] = car;
    }
  }

  // Chien de garde : essai en cours et PC muet -> arret comme STOP (moteur coupe,
  // frein ramene a 0 en rampe, ventilateurs en automatique). L'interface le voit
  // dans status=STOPPED et dans la ligne WARN:PC_SILENCE.
  if ((etat == RUNNING || etat == PAUSED)
      && millis() - derniere_commande_ms > PC_SILENCE_MS) {
    etat = STOPPED;
    c.vitesse_kmh = 0.0f;
    c.pente_pct = 0.0f;
    cmd.vent_manuel = false;
    cmd.vent_force1 = false;
    cmd.vent_force2 = false;
    Serial.println(F("WARN:PC_SILENCE"));
  }
}
