#include "sonde_temp.h"
#include "config.h"
#include <OneWire.h>
#include <DallasTemperature.h>

static OneWire bus_un_fil(PIN_TEMP);
static DallasTemperature sondes(&bus_un_fil);
static DeviceAddress adresse;
static uint32_t debut_conversion_ms = 0;
static uint8_t  repetitions85 = 0;

static void chercher_sonde(Mesures &m) {
  sondes.begin();
  if (sondes.getAddress(adresse, 0)) {
    sondes.setResolution(adresse, 12);       // 0,0625 degre
    if (m.sonde == SONDE_ABSENTE) m.sonde = SONDE_OK;
  } else {
    m.sonde = SONDE_ABSENTE;
  }
}

static void lancer_conversion() {
  sondes.requestTemperatures();               // non bloquant (setWaitForConversion(false))
  debut_conversion_ms = millis();
}

void sonde_temp_init(Mesures &m) {
  sondes.setWaitForConversion(false);
  chercher_sonde(m);
  lancer_conversion();
}

void sonde_temp_gerer(Mesures &m) {
  if (millis() - debut_conversion_ms < TEMP_CONVERSION_MS) return;   // pas fini

  if (m.sonde != SONDE_ABSENTE) {
    const float lecture = sondes.getTempC(adresse);
    if (lecture < -55.0f) {                   // -127 : sonde debranchee
      m.sonde = SONDE_ABSENTE;
      repetitions85 = 0;
    } else if (lecture == 85.0f &&
               !(m.temperature_ms != 0 && fabs(m.temperature_C - 85.0f) < 5.0f)) {
      // 85,0 sans mesure voisine avant : valeur de demarrage de la sonde
      if (repetitions85 < 255) repetitions85++;
      if (repetitions85 >= TEMP_REPETITIONS_85) m.sonde = SONDE_BLOQUEE_85;
    } else {
      m.temperature_C = lecture;
      m.temperature_ms = millis();
      repetitions85 = 0;
      m.sonde = SONDE_OK;
    }
  }

  if (m.sonde == SONDE_ABSENTE) chercher_sonde(m);   // la rechercher si elle manque
  lancer_conversion();
}

bool sonde_temp_fraiche(const Mesures &m) {
  return m.sonde == SONDE_OK && m.temperature_ms != 0 &&
         millis() - m.temperature_ms <= TEMP_FRAICHE_MS;
}
