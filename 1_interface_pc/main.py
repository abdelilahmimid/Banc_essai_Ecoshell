"""Point d'entrée : lance l'application Qt et ouvre la fenêtre principale."""

import sys

sys.dont_write_bytecode = True  

from PySide6.QtCore import QLocale, qInstallMessageHandler
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from configuration.display_ranges import apply_measurement_limits
from configuration.settings import load_settings
from interface.i18n import language
from interface.theme import FONT_FAMILY, apply_theme, build_global_stylesheet


# True : affiche l'écran de vérification (preflight) avant la fenêtre principale.
ENABLE_PREFLIGHT = True


def qt_message_handler(_mode, _context, message: str) -> None:
    """Ignore un warning Qt connu, garde les autres messages visibles."""
    if message.startswith("QFont::setPointSize: Point size <= 0"):
        return

    print(message, file=sys.stderr)


def main() -> int:
    """Point d'entrée de l'application."""
    qInstallMessageHandler(qt_message_handler)
    app = QApplication(sys.argv)
    # Thème, langue et plages d'affichage (page Paramètres), lus avant de construire les fenêtres.
    settings = load_settings()
    apply_theme(settings.display.theme)
    language.set_language(settings.display.language)
    QLocale.setDefault(language.locale())
    apply_measurement_limits(settings.measurement_limits())
    app.setFont(QFont(FONT_FAMILY, 10))
    app.setStyleSheet(build_global_stylesheet())

    from interface.main_window import MainWindow

    # Classes d'axes des graphes connues : nombres des graduations dans la langue choisie.
    language.wrap_tick_strings()

    if ENABLE_PREFLIGHT:
        from PySide6.QtWidgets import QDialog
        from interface.dialogs.preflight_dialog import PreflightDialog

        preflight = PreflightDialog()
        if preflight.exec() != QDialog.Accepted:
            return 0

    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
