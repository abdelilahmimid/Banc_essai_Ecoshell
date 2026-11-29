"""Commandes de réglage de la Mega et envoi pas à pas."""

from communication.mega_config import (
    MegaConfigSender,
    build_set_command,
    differences,
    parse_reply,
)


def test_rampe_envoyee_sans_zeros_inutiles():
    # « 0.1000 » était lu un cran sous 0,1f par la Mega et refusé.
    assert build_set_command("RAMPE_CONS", 0.1) == "SET_CFG:RAMPE_CONS=0.1"
    assert build_set_command("MASSE_KG", 115.0) == "SET_CFG:MASSE_KG=115"


def test_reponses_de_la_mega():
    assert parse_reply("OK:KP=2.0200") == ("ok", "KP", 2.02)
    assert parse_reply("OK:SAVED") == ("saved", "SAVED", None)
    assert parse_reply("ERR:RANGE:KP") == ("err", "RANGE:KP", None)
    assert parse_reply("DATA;seq=1") is None


def test_differences_a_l_echo_pres():
    assert differences({"KP": 2.02}, {"KP": 2.0200}) == []
    assert differences({"KP": 2.02}, {"KP": 2.1}) == ["KP"]


def test_envoi_complet_avec_echo_puis_sauvegarde():
    sent, done = [], []
    sender = MegaConfigSender(sent.append, lambda ok, message: done.append(ok))
    sender.start({"KP": 2.02, "KI": 0.29})
    sender.on_write_complete(sent[-1], True)
    assert sender.handle_line("OK:KP=2.0200")
    sender.on_write_complete(sent[-1], True)
    assert sender.handle_line("OK:KI=0.2900")
    assert sent[-1] == "SAVE_CFG"
    sender.on_write_complete(sent[-1], True)
    assert sender.handle_line("OK:SAVED")
    assert done == [True]
