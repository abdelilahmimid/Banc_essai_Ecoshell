#include <Arduino.h>

// ---- Liaisons -----------------------------------------------------------------
const uint32_t BAUD_PC  = 115200;          // USB vers l'interface
const uint32_t BAUD_BUS = 19200;           // bus RS-485 (Modbus du DYN-200)

// Bus RS-485 : Serial1 sur la Mega (et toute carte qui en a un), SoftwareSerial sinon.
#if defined(HAVE_HWSERIAL1)
  #define BUS Serial1                      // Mega : RO -> D19 (RX1), DI -> D18 (TX1)
#else
  #include <SoftwareSerial.h>
  const uint8_t PIN_BUS_RX = 10;           // Uno / Nano : RO du module RS-485 -> D10
  const uint8_t PIN_BUS_TX = 11;           //              DI du module RS-485 -> D11
  SoftwareSerial BUS(PIN_BUS_RX, PIN_BUS_TX);
#endif

// ---- Broches de la carte du banc ---------------------------------------------
const uint8_t PIN_DE         = 4;          // ENB_L : 1 = le MAX485 emet
const uint8_t PIN_RE_N       = 5;          // ENB_R : 1 = reception coupee
const uint8_t PIN_FREIN_HAUT = 6;          // HI du driver U5 : tenu a 0
const uint8_t PIN_FREIN_BAS  = 7;          // LI du driver U5 : tenu a 0
const uint8_t PIN_VENT       = 42;         // relais K1 et K2 : tenus a 0
const uint8_t PIN_ENB_PROTO  = 49;         // OE du TXS0108 : tenu a 0

// ---- DYN-200 (memes valeurs que le firmware 1.3.0) ---------------------------
const uint8_t  ADRESSE_DYN200     = 1;
const uint16_t DELAI_REPONSE_MS   = 60;
const uint8_t  ECHECS_AVANT_PERTE = 3;     // 300 ms sans reponse -> rs485=LOST
const float    ECHELLE_VITESSE    = 10.0f; // brut 11041 = 1104,1 tr/min
const float    ECHELLE_PUISSANCE  = 100.0f;// brut 104 = 1,04 W

// ---- Cycle --------------------------------------------------------------------
const uint16_t PERIODE_MS = 100;

// ---- Etat du test ---------------------------------------------------------------
enum EtatBanc : uint8_t { IDLE, RUNNING, PAUSED, STOPPED };
EtatBanc etat = IDLE;
float    consigne_vitesse_kmh = 0.0f;      // seulement renvoyee (aucune action)
float    consigne_pente_pct   = 0.0f;      // seulement renvoyee (aucune action)
uint32_t sequence = 0;

// ---- Mesures du DYN-200 -------------------------------------------------------
bool    dyn_ok = false;                    // lu pendant ce cycle
uint8_t echecs = ECHECS_AVANT_PERTE;       // perdu tant qu'il n'a jamais repondu
bool    decimales_lues = false;
uint8_t decimales_couple = 3;              // valeur d'usine du DYN-200
float   couple_Nm = 0.0f;
float   vitesse_trmin = 0.0f;
float   puissance_W = 0.0f;

// ============================================================================
//  Bus RS-485 (MAX485 de la carte ou module RS-485)
// ============================================================================
static uint32_t derniere_activite_us = 0;  // dernier octet emis ou recu

void bus_init() {
  pinMode(PIN_DE, OUTPUT);
  pinMode(PIN_RE_N, OUTPUT);
  digitalWrite(PIN_DE, LOW);               // en reception au demarrage
  digitalWrite(PIN_RE_N, LOW);
#if defined(HAVE_HWSERIAL1)
  BUS.begin(BAUD_BUS, SERIAL_8N2);
#else
  BUS.begin(BAUD_BUS);                     // SoftwareSerial : 8N1, le 2e bit de stop est ajoute a l'envoi
#endif
  derniere_activite_us = micros();
}

// Au moins 3 ms de silence entre deux trames (1 octet = 0,57 ms a 19 200 bauds).
void bus_attendre_silence() {
  while (micros() - derniere_activite_us < 3000UL) {
  }
}

void bus_vider_reception() {
  while (BUS.available()) BUS.read();
}

void bus_envoyer(const uint8_t *octets, uint8_t n) {
  digitalWrite(PIN_RE_N, HIGH);            // reception coupee
  digitalWrite(PIN_DE, HIGH);              // le MAX485 emet
  delayMicroseconds(50);
#if defined(HAVE_HWSERIAL1)
  BUS.write(octets, n);
  BUS.flush();                             // attend le dernier bit
#else
  for (uint8_t i = 0; i < n; i++) {
    BUS.write(octets[i]);                  // envoi bloquant, bit par bit
    delayMicroseconds(1000000UL / BAUD_BUS);   // 2e bit de stop (format 8N2)
  }
#endif
  digitalWrite(PIN_DE, LOW);               // retour en reception
  digitalWrite(PIN_RE_N, LOW);
  derniere_activite_us = micros();
}

uint8_t bus_recevoir(uint8_t *tampon, uint8_t attendu, uint16_t delai_ms) {
  uint8_t recu = 0;
  const uint32_t debut = millis();
  while (recu < attendu && millis() - debut < delai_ms) {
    if (BUS.available()) {
      tampon[recu++] = BUS.read();
      derniere_activite_us = micros();
    }
  }
  return recu;
}

uint16_t crc16_modbus(const uint8_t *octets, uint8_t n) {
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < n; i++) {
    crc ^= octets[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
    }
  }
  return crc;
}

// ============================================================================
//  DYN-200 en Modbus RTU (fonction 03H)
//    registre 00H : couple (N.m, decimales lues en 08H)
//    registre 02H : vitesse (tr/min x 10)    registre 04H : puissance (W x 100)
//  Chaque valeur = entier 32 bits sur 2 registres.
// ============================================================================
bool lire_registres(uint16_t registre, uint8_t nombre, uint8_t *donnees) {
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
  if (bus_recevoir(reponse, attendu, DELAI_REPONSE_MS) < attendu) return false;
  const uint16_t crc_recu = reponse[attendu - 2] | (reponse[attendu - 1] << 8);
  if (crc16_modbus(reponse, attendu - 2) != crc_recu) return false;
  if (reponse[0] != ADRESSE_DYN200 || reponse[1] != 0x03) return false;
  if (reponse[2] != 2 * nombre) return false;
  memcpy(donnees, reponse + 3, 2 * nombre);
  return true;
}

int32_t entier32(const uint8_t *o) {
  return (int32_t)(((uint32_t)o[0] << 24) | ((uint32_t)o[1] << 16) |
                   ((uint32_t)o[2] << 8) | o[3]);
}

float puissance_de_dix(uint8_t n) {
  float p = 1.0f;
  while (n--) p *= 10.0f;
  return p;
}

// Nombre de decimales du couple (registre 08H) : relu tant qu'il n'a pas repondu,
// au cas ou le 24 V arrive apres l'USB.
void dyn200_lire_decimales() {
  uint8_t donnees[4];
  if (lire_registres(0x08, 2, donnees)) {
    const int32_t valeur = entier32(donnees);
    if (valeur >= 0 && valeur <= 4) decimales_couple = (uint8_t)valeur;
    decimales_lues = true;
  }
}

void dyn200_lire() {
  if (!decimales_lues) dyn200_lire_decimales();
  uint8_t d[12];
  dyn_ok = lire_registres(0x00, 6, d);
  if (dyn_ok) {
    echecs = 0;
    couple_Nm     = entier32(d) / puissance_de_dix(decimales_couple);
    vitesse_trmin = entier32(d + 4) / ECHELLE_VITESSE;
    puissance_W   = entier32(d + 8) / ECHELLE_PUISSANCE;
  } else if (echecs < 255) {
    echecs++;
  }
}

bool dyn200_perdu() {
  return echecs >= ECHECS_AVANT_PERTE;
}

// ============================================================================
//  Liaison avec l'interface (USB)
// ============================================================================
static char    ligne[48];
static uint8_t longueur = 0;

float borne(float x, float bas, float haut) {
  return x < bas ? bas : (x > haut ? haut : x);
}

void executer(char *texte) {
  for (char *p = texte; *p; p++) *p = toupper(*p);

  if (strcmp(texte, "PING") == 0) {
    Serial.println(F("PONG"));
    return;
  }
  if (strcmp(texte, "VERSION") == 0) {
    Serial.println(F("VERSION:TEST_COUPLE_1.1"));
    return;
  }
  if (strcmp(texte, "START") == 0) {
    etat = RUNNING;
  } else if (strcmp(texte, "PAUSE") == 0) {
    etat = PAUSED;
  } else if (strcmp(texte, "STOP") == 0) {
    etat = STOPPED;
    consigne_vitesse_kmh = 0.0f;
    consigne_pente_pct = 0.0f;
  } else if (strcmp(texte, "RESET") == 0) {
    etat = IDLE;
    consigne_vitesse_kmh = 0.0f;
    consigne_pente_pct = 0.0f;
    sequence = 0;
  } else if (strncmp(texte, "SET_SPEED:", 10) == 0) {
    consigne_vitesse_kmh = borne(atof(texte + 10), 0.0f, 30.0f);
  } else if (strncmp(texte, "SET_SLOPE:", 10) == 0) {
    consigne_pente_pct = borne(atof(texte + 10), 0.0f, 7.0f);
  } else {
    Serial.println(F("ERR:UNKNOWN"));      // GET_CFG, SET_CFG, SET_FAN... : pas dans ce test
    return;
  }
  Serial.println(F("OK"));
}

void liaison_pc_lire() {
  while (Serial.available() > 0) {
    const char car = (char)Serial.read();
    if (car == '\r') continue;
    if (car == '\n') {
      ligne[longueur] = '\0';
      if (longueur > 0) executer(ligne);
      longueur = 0;
    } else if (longueur < sizeof(ligne) - 1) {
      ligne[longueur++] = car;
    }
  }
}

const __FlashStringHelper *texte_etat() {
  switch (etat) {
    case RUNNING: return F("RUNNING");
    case PAUSED:  return F("PAUSED");
    case STOPPED: return F("STOPPED");
    default:      return F("IDLE");
  }
}

void trame_data_publier() {
  Serial.print(F("DATA;seq="));
  Serial.print(sequence++);
  Serial.print(F(";t_ms="));
  Serial.print(millis());

  if (dyn_ok) {                            // DYN-200 lu pendant ce cycle
    Serial.print(F(";torque="));
    Serial.print(couple_Nm, 3);
    Serial.print(F(";speed="));
    Serial.print(vitesse_trmin, 1);
    Serial.print(F(";mech_power="));
    Serial.print(puissance_W, 2);
  }

  Serial.print(F(";fan_in=0;fan_out=0"));  // D42 tenu a 0 : vrai etat des relais
  Serial.print(F(";slope="));
  Serial.print(consigne_pente_pct, 1);
  Serial.print(F(";speed_setpoint="));
  Serial.print(consigne_vitesse_kmh, 1);
  Serial.print(F(";brake_pwm=0;brake_torque=0.000"));  // D6, D7 tenus a 0
  Serial.print(F(";rs485="));
  Serial.print(dyn200_perdu() ? F("LOST") : F("OK"));
  Serial.print(F(";faults="));
  Serial.print(dyn200_perdu() ? F("RS485_LOST") : F("NONE"));
  Serial.print(F(";status="));
  Serial.println(texte_etat());
}

// ============================================================================
void setup() {
  // En premier : tout ce qui commande de la puissance est coupe.
  pinMode(PIN_FREIN_HAUT, OUTPUT);
  pinMode(PIN_FREIN_BAS, OUTPUT);
  digitalWrite(PIN_FREIN_HAUT, LOW);
  digitalWrite(PIN_FREIN_BAS, LOW);
  if (PIN_VENT < NUM_DIGITAL_PINS) {       // D42 et D49 n'existent que sur la Mega
    pinMode(PIN_VENT, OUTPUT);
    digitalWrite(PIN_VENT, LOW);
  }
  if (PIN_ENB_PROTO < NUM_DIGITAL_PINS) {
    pinMode(PIN_ENB_PROTO, OUTPUT);
    digitalWrite(PIN_ENB_PROTO, LOW);
  }

  Serial.begin(BAUD_PC);
  bus_init();
  dyn200_lire_decimales();
  Serial.println(F("READY"));              // effacee par l'interface avant le PING
}

void loop() {
  liaison_pc_lire();

  static uint32_t dernier_cycle_ms = 0;
  const uint32_t maintenant = millis();
  if (maintenant - dernier_cycle_ms < PERIODE_MS) return;
  dernier_cycle_ms = maintenant;

  dyn200_lire();
  trame_data_publier();
}
