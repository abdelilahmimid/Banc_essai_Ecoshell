"""Décodage des trames du firmware et grandeurs dérivées."""

from communication.protocol import (
    HARDWARE_LIMITS,
    MEASUREMENT_LIMITS,
    complete_derived_measurements,
    measurement_range_violations,
    parse_data_line,
)

FIRMWARE_LINE = (
    "DATA;seq=12;t_ms=1200;torque=2.640;speed=680.1;mech_power=188.02;temp=22.1;"
    "fan_in=0;fan_out=1;fan_mode=AUTO;slope=3.0;speed_setpoint=20.0;v_kmh=20.00;"
    "v_ramp=20.00;u_ff=11.53;u_kp=0.10;u_ki=0.30;u_cmd=11.93;duty=248;reg_lim=NONE;"
    "brake_pwm=120;brake_torque=0.660;brake_i=0.176;brake_corr=0.000;brake_mode=LIN;"
    "rs485=OK;faults=NONE;status=RUNNING"
)


def test_trame_du_firmware_1_4_1_sans_cle_inconnue():
    values, unknown = parse_data_line(FIRMWARE_LINE)
    assert unknown == []
    assert values["TOR"] == 2.64
    assert values["STATUS"] == "RUNNING"
    assert values["REG_LIM"] == "NONE"
    assert values["LINK_RS485"] == "OK"
    assert values["FAN_OUT"] == 1.0


def test_ligne_de_debug_jamais_lue_comme_mesure():
    assert parse_data_line("Speed: 12") == ({}, [])


def test_alarme_sur_la_plage_du_materiel_pas_sur_l_affichage():
    original = dict(MEASUREMENT_LIMITS)
    try:
        MEASUREMENT_LIMITS["MECH_PWR"] = (50.0, 1000.0)   # plage d'affichage réglée
        assert measurement_range_violations({"MECH_PWR": 0.0}) == {}
        assert "MECH_PWR" in measurement_range_violations({"MECH_PWR": 1500.0})
        assert HARDWARE_LIMITS["MOT_CURR"] == (0.0, 20.0)
    finally:
        MEASUREMENT_LIMITS.clear()
        MEASUREMENT_LIMITS.update(original)


def test_puissance_mecanique_positive_quel_que_soit_le_sens_du_couple():
    result = complete_derived_measurements({"TOR": -2.0, "SPD": 600.0})
    assert round(result["MECH_PWR"], 1) == 125.7
