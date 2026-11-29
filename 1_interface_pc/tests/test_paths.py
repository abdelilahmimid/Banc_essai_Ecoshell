"""Dossiers de l'application : projet en développement, Documents en version installée."""

import sys

from configuration import paths


def test_developpement_garde_le_dossier_du_projet(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert paths.data_directory() == paths.application_directory()


def test_version_installee_dans_documents(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths, "documents_directory", lambda: tmp_path)
    assert paths.data_directory() == tmp_path / "Banc d'essai"
    assert paths.exports_directory() == tmp_path / "Banc d'essai" / "exports"
