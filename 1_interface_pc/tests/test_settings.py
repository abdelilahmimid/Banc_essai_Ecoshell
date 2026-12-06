"""Lecture de settings.json : valeurs hors bornes refusées."""

import json

from configuration.settings import Settings, load_settings, save_settings


def test_rapport_de_courroie_nul_remplace_par_la_valeur_par_defaut():
    settings = Settings.from_dict({"bench": {"transmission_ratio": 0}})
    assert settings.bench.transmission_ratio == 4.0
    assert settings.load_warnings
    assert settings.brake_torque_setpoint_nm(3) > 0


def test_masse_negative_et_debit_inconnu():
    settings = Settings.from_dict({"mega": {"masse_kg": -5}, "link": {"baudrate": 12345}})
    assert settings.mega.masse_kg == 115.0
    assert settings.link.baudrate == 115200
    assert len(settings.load_warnings) == 2


def test_reglages_valides_gardes_sans_avertissement(tmp_path):
    path = tmp_path / "settings.json"
    original = Settings()
    original.mega.masse_kg = 81.0
    assert save_settings(original, path)
    loaded = load_settings(path)
    assert loaded.mega.masse_kg == 81.0
    assert loaded.load_warnings == []
    assert "load_warnings" not in json.loads(path.read_text(encoding="utf-8"))


def test_couple_attendu_au_couplemetre():
    settings = Settings()
    # m × g / 100 × r_rouleau : 0,903 N·m par % pour 115 kg et r = 0,080 m.
    assert round(settings.dyn200_torque_per_percent(), 3) == 0.903
