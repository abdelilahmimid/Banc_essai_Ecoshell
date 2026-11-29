"""Éditeurs Qt des réglages du banc."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDoubleSpinBox,
    QHBoxLayout,
    QPushButton,
    QWidget,
)

from interface.i18n.language import locale as language_locale
from interface.widgets.components import ElidedLabel


class DecimalSpinBox(QDoubleSpinBox):
    """Boîte décimale dans la langue de l'interface : « 0,254 » en français, « 0.254 »
    en anglais ; la virgule et le point sont acceptés tous les deux.

    Seul l'affichage change : value() reste un float, et les commandes
    envoyées à la Mega gardent le point (SET_CFG:R_ROUE_M=0.2540).
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setLocale(language_locale())
        self.setGroupSeparatorShown(False)

    def _local_decimals(self, text: str) -> str:
        """Point ou virgule tapé → séparateur décimal de la langue affichée."""
        separator = self.locale().decimalPoint()
        other = "." if separator == "," else ","
        return text.replace(other, separator)

    def validate(self, text: str, position: int):
        """Le séparateur « de l'autre langue » est accepté et remplacé."""
        return super().validate(self._local_decimals(text), position)

    def valueFromText(self, text: str) -> float:
        """« 0,254 » ou « 0.254 » → 0.254."""
        return super().valueFromText(self._local_decimals(text))


class FieldLabel(ElidedLabel):
    """Libellé d'un réglage : entier si la place le permet, sinon terminé par « … ».

    Le texte complet reste en infobulle. La taille voulue est celle du texte entier :
    le libellé reprend toute sa longueur dès que le panneau s'élargit.
    """

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        margins = self.contentsMargins()
        width = (
            self.fontMetrics().horizontalAdvance(self.full_text())
            + margins.left() + margins.right() + 2 * self.margin() + 2
        )
        return QSize(max(hint.width(), width), hint.height())


class SegmentedChoice(QWidget):
    """Choix exclusif en boutons accolés (Foncé | Clair) : tout est visible, un clic suffit."""

    changed = Signal(object)

    def __init__(self, options: list[tuple[str, object]], height: int = 26, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._values = [value for _label, value in options]
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        last = len(options) - 1
        for index, (label, _value) in enumerate(options):
            button = QPushButton(label)
            button.setObjectName(
                "SettingsSegmentLeft" if index == 0
                else "SettingsSegmentRight" if index == last
                else "SettingsSegmentMiddle"
            )
            button.setCheckable(True)
            button.setFixedHeight(height)
            button.setCursor(Qt.PointingHandCursor)
            self._group.addButton(button, index)
            layout.addWidget(button)
        self._current = 0
        self._group.button(0).setChecked(True)
        self._group.idClicked.connect(self._on_clicked)

    def _on_clicked(self, index: int) -> None:
        """Signale le choix seulement s'il a changé."""
        if index == self._current:
            return
        self._current = index
        self.changed.emit(self._values[index])

    def currentData(self):
        """Valeur du bouton coché."""
        return self._values[self._current]

    def setCurrentData(self, value) -> None:
        """Coche le bouton de cette valeur, sans émettre « changed »."""
        index = self._values.index(value) if value in self._values else 0
        self._current = index
        self._group.button(index).setChecked(True)

    def button(self, value) -> QPushButton:
        """Bouton d'une valeur (tests, infobulles)."""
        return self._group.button(self._values.index(value))
