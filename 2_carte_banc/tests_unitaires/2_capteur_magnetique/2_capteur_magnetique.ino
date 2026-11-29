#if !defined(__AVR_ATmega2560__)
#error "Choisir Outils > Type de carte > Arduino Mega or Mega 2560."
#endif

#define VERSION_TEST "TEST_FREIN_MECA_1.0"

const uint32_t BAUD_PC        = 115200;
const uint16_t PERIODE_MS     = 100;     // une trame toutes les 100 ms
const uint8_t  PIN_CAPTEUR    = 3;       // J5 "+" (FREIN) -> D3
const bool     CAPTEUR_NO     = true;    // true : contact ferme quand l'aimant est la
const uint16_t ANTI_REBOND_MS = 20;

// Sorties de puissance de la carte : tenues a l'arret
const uint8_t PIN_DE         = 4;        // MAX485 : n'emet pas
const uint8_t PIN_RE_N       = 5;        // MAX485 : reception coupee
const uint8_t PIN_FREIN_HAUT = 6;        // frein a hysteresis coupe
const uint8_t PIN_FREIN_BAS  = 7;
const uint8_t PIN_VENT       = 42;       // relais K1 et K2 au repos
const uint8_t PIN_ENB_PROTO  = 49;       // TXS0108 desactive

enum EtatBanc : uint8_t { IDLE, RUNNING, PAUSED, STOPPED };
EtatBanc etat = IDLE;
float    consigne_vitesse_kmh = 0.0f;    // seulement renvoyee
float    consigne_pente_pct   = 0.0f;    // seulement renvoyee
uint32_t sequence = 0;

bool     frein_serre = false;            // etat publie (apres anti-rebond)
bool     derniere_lecture = false;
uint32_t instant_front_ms = 0;

// ---- Capteur Reed -------------------------------------------------------------
bool aimant_lu() {
  const bool contact_ferme = (digitalRead(PIN_CAPTEUR) == LOW);
  return CAPTEUR_NO ? contact_ferme : !contact_ferme;
}

void frein_meca_lire() {
  const bool lecture = aimant_lu();
  if (lecture != derniere_lecture) {     // le contact bouge : on attend qu'il se calme
    derniere_lecture = lecture;
    instant_front_ms = millis();
  }
  if (lecture != frein_serre && millis() - instant_front_ms >= ANTI_REBOND_MS) {
    frein_serre = lecture;
  }
}

// ---- Liaison avec l'interface ------------------------------------------------------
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
    Serial.println(F("VERSION:" VERSION_TEST));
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
    consigne_pente_pct = borne(atof(texte + 10), 0.0f, 6.0f);
  } else if (strncmp(texte, "SET_FAN:", 8) == 0) {
    // ventilateurs hors de ce test : commande acceptee mais ignoree (D42 reste a 0)
  } else {
    Serial.println(F("ERR:UNKNOWN"));    // GET_CFG, SET_CFG... : pas dans ce test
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
  Serial.print(F(";brake_contact="));    // frein mecanique : 1 = serre
  Serial.print(frein_serre ? 1 : 0);
  Serial.print(F(";slope="));
  Serial.print(consigne_pente_pct, 1);
  Serial.print(F(";speed_setpoint="));
  Serial.print(consigne_vitesse_kmh, 1);
  Serial.print(F(";brake_pwm=0;brake_torque=0.000"));   // D6, D7 tenus a 0
  Serial.print(F(";faults=NONE;status="));
  Serial.println(texte_etat());
}

// ============================================================================
void setup() {
  // En premier : rien de la carte ne commande de puissance.
  const uint8_t a_zero[] = {PIN_DE, PIN_FREIN_HAUT, PIN_FREIN_BAS, PIN_VENT, PIN_ENB_PROTO};
  for (uint8_t i = 0; i < sizeof(a_zero); i++) {
    pinMode(a_zero[i], OUTPUT);
    digitalWrite(a_zero[i], LOW);
  }
  pinMode(PIN_RE_N, OUTPUT);
  digitalWrite(PIN_RE_N, HIGH);

  pinMode(PIN_CAPTEUR, INPUT_PULLUP);    // pas de resistance sur la carte
  delay(2);
  frein_serre = aimant_lu();
  derniere_lecture = frein_serre;

  Serial.begin(BAUD_PC);
  Serial.println(F("READY"));            // effacee par l'interface avant le PING
}

void loop() {
  liaison_pc_lire();
  frein_meca_lire();

  static uint32_t dernier_cycle_ms = 0;
  const uint32_t maintenant = millis();
  if (maintenant - dernier_cycle_ms < PERIODE_MS) return;
  dernier_cycle_ms = maintenant;

  trame_data_publier();
}
