"""Petits outils communs pour exposer les graphiques aux technologies d'assistance."""

from PySide6.QtWidgets import QWidget

from interface.i18n.language import set_accessibility_text


def describe_chart(plot: QWidget, name: str, description: str) -> None:
    """Expose le nom et la description du graphique sans ajouter de texte visible."""
    set_accessibility_text(plot, name=name, description=description)
