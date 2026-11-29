#include "trame_data.h"
#include "sonde_temp.h"
#include "config.h"
#include "parametres.h"
#include "regulation.h"
#include "frein.h"

static uint32_t sequence = 0;

void trame_data_remettre_a_zero() { sequence = 0; }

static const __FlashStringHelper *texte_etat(EtatBanc etat) {
  switch (etat) {
    case RUNNING: return F("RUNNING");
    case PAUSED:  return F("PAUSED");
    case STOPPED: return F("STOPPED");
    default:      return F("IDLE");
  }
}

static const __FlashStringHelper *texte_limite(LimiteRegulation l) {
  switch (l) {
    case LIM_AUCUNE:      return F("NONE");
    case LIM_SANS_MESURE: return F("NO_MEAS");
    case LIM_U_MIN:       return F("U_MIN");
    case LIM_U_MAX:       return F("U_MAX");
    case LIM_I_MAX:       return F("I_MAX");
    case LIM_D_MAX:       return F("D_MAX");
    case LIM_RAMPE_D:     return F("RAMP_D");
    default:              return F("OFF");
  }
}

void trame_data_publier(const Consignes &c, const Mesures &m, const Commandes &cmd, EtatBanc etat) {
  Serial.print(F("DATA;seq="));
  Serial.print(sequence++);
  Serial.print(F(";t_ms="));
  Serial.print(millis());

  if (m.dyn_ok) {                              // DYN-200 lu pendant ce cycle
    Serial.print(F(";torque="));
    Serial.print(m.couple_Nm, 3);
    Serial.print(F(";speed="));
    Serial.print(m.vitesse_rouleau_trmin, 1);
    Serial.print(F(";mech_power="));
    Serial.print(m.puissance_W, 2);
  }

  if (m.sonde == SONDE_ABSENTE) {
    Serial.print(F(";temp=-127.0"));
  } else if (m.sonde == SONDE_BLOQUEE_85) {
    Serial.print(F(";temp=85.0"));
  } else if (sonde_temp_fraiche(m)) {
    Serial.print(F(";temp="));
    Serial.print(m.temperature_C, 1);
  }

  Serial.print(F(";fan_in="));                // relais K1 (ventilateur 1)
  Serial.print(cmd.vent1 ? 1 : 0);
  Serial.print(F(";fan_out="));               // relais K2 (ventilateur 2)
  Serial.print(cmd.vent2 ? 1 : 0);
  Serial.print(F(";fan_mode="));
  Serial.print(cmd.vent_manuel ? F("MANUAL") : F("AUTO"));

  if (m.vehicule_ok) {                         // reponse 0xAA valide pendant ce cycle
    Serial.print(F(";bat_volt="));
    Serial.print(m.U_bat_V, 3);
    Serial.print(F(";bat_curr="));
    Serial.print(m.I_bat_A, 3);
    Serial.print(F(";mot_volt="));
    Serial.print(m.U_mot_V, 3);
    Serial.print(F(";mot_curr="));
    Serial.print(m.I_mot_A, 3);
  }

  Serial.print(F(";slope="));
  Serial.print(c.pente_pct, 1);
  Serial.print(F(";speed_setpoint="));
  Serial.print(c.vitesse_kmh, 1);

  // Regulation de vitesse (PI) : pour regler Kp et Ki depuis l'interface
  const EtatRegulation &reg = regulation_etat();
  if (m.dyn_ok) {
    Serial.print(F(";v_kmh="));
    Serial.print(reg.v_kmh, 2);
  }
  Serial.print(F(";v_ramp="));
  Serial.print(reg.v_r, 2);
  Serial.print(F(";u_ff="));
  Serial.print(reg.U_ff, 2);
  Serial.print(F(";u_kp="));
  Serial.print(reg.U_p, 2);
  Serial.print(F(";u_ki="));
  Serial.print(reg.U_i, 2);
  Serial.print(F(";u_cmd="));
  Serial.print(reg.U, 2);
  Serial.print(F(";duty="));
  Serial.print(cmd.D_pourmille);
  Serial.print(F(";reg_lim="));
  Serial.print(texte_limite(reg.limite));
  Serial.print(F(";brake_pwm="));
  Serial.print(cmd.brake_pwm);
  Serial.print(F(";brake_torque="));             // couple demande au frein (1.4.0)
  Serial.print(cmd.mb_voulu_Nm, 3);
  Serial.print(F(";brake_i="));                  // courant de bobine vise : alpha x U / R (A)
  Serial.print(cmd.alpha * P.u_frein / P.r_bobine, 3);
  Serial.print(F(";brake_corr="));               // correction par le couple mesure (mode 2)
  Serial.print(cmd.alpha_corr, 3);
  Serial.print(F(";brake_mode="));
  Serial.print(frein_texte_mode());
  Serial.print(F(";rs485="));
  Serial.print(m.dyn_perdu ? F("LOST") : F("OK"));
  Serial.print(F(";faults="));
  Serial.print(m.dyn_perdu ? F("RS485_LOST") : F("NONE"));
  Serial.print(F(";status="));
  Serial.println(texte_etat(etat));
}
