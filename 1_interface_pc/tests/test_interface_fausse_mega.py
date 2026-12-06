"""Essai complet de l'interface hors écran avec la fausse Mega."""

import time

import pytest

from tests import fake_mega


@pytest.fixture
def window(monkeypatch, tmp_path):
    opened = fake_mega.install(monkeypatch)
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from interface.dialogs.connection_dialog import SerialSettings
    from interface.main_window import MainWindow

    main = MainWindow(settings_path=tmp_path / "settings.json", archive_dir=tmp_path / "historique")
    messages = []
    original = main.add_log_message

    def capture(message, level="information"):
        messages.append((level, message))
        original(message, level)

    main.add_log_message = capture
    main.serial_settings = SerialSettings(port="COM5", baudrate=115200)

    def wait(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    main._begin_connection()
    wait(3.0)
    yield main, opened, messages, wait
    main._serial_thread.quit()
    main._serial_thread.wait(2000)


def test_connexion_version_et_aucun_champ_inconnu(window):
    main, opened, messages, wait = window
    assert main.is_connected
    wait(1.5)
    texts = [message for _level, message in messages]
    assert "Firmware de la Mega : 1.4.1" in texts
    assert not any("Champ inconnu" in text for text in texts)
    # Hors essai, les cartes montrent la mesure (rien n'est enregistré).
    assert main.supervision_page.sensor_cards["TEMP"].value_label.text() == "22,0"
    assert main.recorded_data == []
    # PING de maintien (chien de garde du firmware 1.4.2).
    assert opened["port"].received.count("PING") >= 3


def test_arret_decide_par_la_carte(window):
    main, opened, messages, wait = window
    # Réglages du PC différents de ceux de la fausse Mega : pas de fenêtre de choix.
    main._confirm_mega_ready = lambda: True
    main.on_start_clicked()
    wait(1.0)
    assert main.is_running
    assert not main.toolbar.reset_button.isEnabled()
    opened["port"].state = "STOPPED"      # chien de garde de la Mega, par exemple
    wait(1.0)
    assert not main.is_running
    assert any("arrêté l'essai d'elle-même" in message for _level, message in messages)


def test_arret_par_la_carte_avec_cause_07_12(window):
    main, opened, messages, wait = window
    main._confirm_mega_ready = lambda: True
    main.on_start_clicked()
    wait(1.0)
    assert main.is_running
    opened["port"].faults = "OVERSPEED"   # couche sécurité de la Mega : survitesse
    wait(0.5)
    opened["port"].state = "STOPPED"
    wait(1.0)
    assert not main.is_running
    assert any(level == "defaut" and "survitesse" in message for level, message in messages)
    assert any("arrêté l'essai : survitesse" in message for _level, message in messages)


def test_consigne_decimale_confirmee_07_12(window):
    main, opened, messages, wait = window
    main._confirm_mega_ready = lambda: True
    main.on_start_clicked()
    wait(1.0)
    main.on_apply_clicked(12.5, 0.8)
    wait(1.0)
    assert "SET_SPEED:12.5" in opened["port"].received
    assert "SET_SLOPE:0.8" in opened["port"].received
    assert any("12,5" in message and "confirmée" in message for _level, message in messages)
    assert any("0,8" in message and "confirmée" in message for _level, message in messages)
