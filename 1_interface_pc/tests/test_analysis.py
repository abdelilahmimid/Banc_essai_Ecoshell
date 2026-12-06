"""Calculs de l'analyse d'essai et formats d'affichage."""

from services.trial_analysis import analyse_samples
from services.trial_review import speed_from_rpm, speed_unit
from storage.trial_archive import TrialSummary


def test_distance_a_vitesse_constante():
    # 20 km/h pendant 36 s = 0,2 km.
    rpm = 20.0 / (2 * 3.141592653589793 * 0.078 * 60 / 1000)
    samples = [{"time": t / 10, "SPD": rpm, "TOR": 2.0} for t in range(0, 361)]
    report = analyse_samples(samples, 0.078)
    assert abs(report.distance_km - 0.2) < 0.002


def test_historique_toujours_en_km_h(tmp_path):
    trial = TrialSummary.__new__(TrialSummary)
    trial.settings = {}               # essai archivé avant l'enregistrement des réglages
    assert speed_unit(trial) == "km/h"
    # Rayon du rouleau 0,080 m (D=160 mm) depuis le 07/12/2026 : 680,1 tr/min = 20,5 km/h.
    assert round(speed_from_rpm(trial, 680.1), 1) == 20.5


def test_minutes_secondes_sans_60():
    from interface.pages.analysis.tables import format_minutes_seconds

    assert format_minutes_seconds(59.96) == "1:00,0"
    assert format_minutes_seconds(533.4) == "8:53,4"
