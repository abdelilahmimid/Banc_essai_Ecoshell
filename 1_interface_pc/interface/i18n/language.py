"""Langue de l'interface (français / anglais), changée en direct comme le thème.

Le code reste écrit en français. Tout texte posé sur un widget passe par tr() :
constructeurs et méthodes Qt (setText, setToolTip, addItem...) sont enveloppés une
fois pour toutes au chargement de ce module. Le texte français d'origine reste
attaché au widget (_texte_source...) : le changement de langue le retraduit sur place,
sans reconstruire les fenêtres.

Les traductions sont dans interface/i18n/translations_en.py (textes exacts et modèles).
En anglais, les nombres prennent le point décimal (0.254 au lieu de 0,254).
"""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QWidget,
)

LANGUAGE_FR = "fr"
LANGUAGE_EN = "en"
LANGUAGE_LABELS = {LANGUAGE_FR: "Français", LANGUAGE_EN: "English"}
LOCALES = {
    LANGUAGE_FR: QLocale(QLocale.French, QLocale.Belgium),
    LANGUAGE_EN: QLocale(QLocale.English, QLocale.UnitedKingdom),
}

# Rôle Qt où les listes et les tableaux gardent le texte français d'origine.
SOURCE_ROLE = Qt.UserRole + 371
ACCESSIBLE_SOURCE_ROLE = Qt.UserRole + 372

_current = LANGUAGE_FR
_cache: dict[str, str] = {}
_CACHE_MAX = 20000
_texts: dict[str, str] | None = None
_templates: list[tuple[re.Pattern, str]] | None = None

_LETTER = re.compile(r"[A-Za-zÀ-ÿŒœ]")
_DECIMAL_COMMA = re.compile(r"(?<=\d),(?=\d)")
_HTML_PART = re.compile(r"(<[^>]+>)")
_SEPARATORS = (" ; ", "  ·  ", " · ", " | ")
# Puces, flèches et numéros devant un texte (« •  », « ━  », « ▾  », « 7.  »).
_PREFIX = re.compile(r"([^\wÀ-ÿ«“(]+|\d+\.\s+)(\S.*)\Z", re.S)
# Ponctuation finale ajoutée au texte d'origine (« … enregistrés. »).
_ENDINGS = (" :", ".", "…", ":")
_ENGLISH_SEPARATORS = {" ; ": "; "}


def current_language() -> str:
    """Langue en service (« fr » ou « en »)."""
    return _current


def locale() -> QLocale:
    """Locale Qt de la langue en service (boîtes à nombres)."""
    return LOCALES[_current]


def set_language(code: str) -> str:
    """Choisit la langue (au démarrage, avant de construire les fenêtres)."""
    global _current
    _current = LANGUAGE_EN if code == LANGUAGE_EN else LANGUAGE_FR
    _cache.clear()
    return _current


# --- Traduction ------------------------------------------------------------------

def _load() -> None:
    """Charge les traductions la première fois qu'on en a besoin."""
    global _texts, _templates
    if _texts is not None:
        return
    from interface.i18n.translations_en import TEMPLATES, TEXTS

    _texts = dict(TEXTS)
    compiled = []
    for french, english in TEMPLATES:
        if french.startswith("re:"):
            pattern = french[3:]
        else:
            pieces = re.split(r"(\{\})", french)
            pattern = "".join(
                "(.+?)" if piece == "{}" else re.escape(piece) for piece in pieces
            )
        compiled.append((re.compile(pattern + r"\Z", re.S), english))
    _templates = compiled


def english_decimals(text: str) -> str:
    """Virgule décimale française → point anglais (« 0,254 » → « 0.254 »)."""
    return _DECIMAL_COMMA.sub(".", text)


def tr(text):
    """Texte français → texte de la langue en service (inchangé en français)."""
    if _current == LANGUAGE_FR or not isinstance(text, str) or not text:
        return text
    cached = _cache.get(text)
    if cached is not None:
        return cached
    result = english_decimals(_translate(text, depth=0))
    if len(_cache) > _CACHE_MAX:
        _cache.clear()
    _cache[text] = result
    return result


def set_accessibility_text(widget: QWidget, name: str | None = None,
                           description: str | None = None) -> None:
    """Définit un nom et une description qui suivent les changements de langue."""
    if name is not None:
        widget._accessible_name_source = name
        widget.setAccessibleName(tr(name))
    if description is not None:
        widget._accessible_description_source = description
        widget.setAccessibleDescription(tr(description))


def _lookup(text: str) -> str | None:
    """Texte connu tel quel, ou à la ponctuation finale / à la majuscule près."""
    found = _texts.get(text)
    if found is not None:
        return found
    stripped = text.strip()
    if stripped and stripped != text:
        found = _lookup(stripped)
        if found is not None:
            start = text.index(stripped[0])
            return text[:start] + found + text[start + len(stripped):]
    for ending in _ENDINGS:
        if text.endswith(ending) and len(text) > len(ending):
            found = _texts.get(text[: -len(ending)])
            if found is not None:
                return found + ending.strip()
    if text[:1].islower():
        found = _texts.get(text[0].upper() + text[1:])
        if found is not None and not found[:2].isupper():
            return found[0].lower() + found[1:]
    return None


def _translate(text: str, depth: int) -> str:
    """Traduction anglaise : texte exact, modèle, morceaux HTML, lignes, puis parties."""
    _load()
    if not _LETTER.search(text):
        return text
    found = _lookup(text)
    if found is not None:
        return found
    if depth > 4:
        return text
    if "<" in text and ">" in text:
        parts = _HTML_PART.split(text)
        if len(parts) > 1:
            translated = [
                part if part.startswith("<") or not part.strip()
                else html.escape(_translate(html.unescape(part), depth + 1), quote=False)
                for part in parts
            ]
            return "".join(translated)
    match = _PREFIX.match(text)
    if match:
        rest = _translate(match.group(2), depth + 1)
        if rest != match.group(2):
            return match.group(1) + rest
    if "\n" in text:
        translated = _translate_lines(text.split("\n"), depth)
        if translated is not None:
            return translated
    for pattern, english in _templates:
        match = pattern.match(text)
        if match:
            return _translate_template(pattern, english, text, depth)
    for separator in _SEPARATORS:
        if separator in text:
            parts = text.split(separator)
            translated = [_translate(part, depth + 1) for part in parts]
            if translated != parts:
                # Ponctuation anglaise : pas d'espace avant le point-virgule.
                return _ENGLISH_SEPARATORS.get(separator, separator).join(translated)
    return text


def _translate_lines(lines: list[str], depth: int) -> str | None:
    """Texte sur plusieurs lignes : les plus longs blocs de lignes connus d'abord
    (une infobulle « Libellé\nExplication sur deux lignes » se traduit en deux blocs)."""
    result, index, changed = [], 0, False
    while index < len(lines):
        for end in range(len(lines), index, -1):
            block = "\n".join(lines[index:end])
            translated = _lookup(block)
            if translated is None and end - index == 1:
                translated = _translate(block, depth + 1)
            elif translated is None:
                for pattern, english in _templates:
                    multiline = "\n" in pattern.pattern or "\\n" in pattern.pattern
                    if multiline and pattern.match(block):
                        translated = _translate_template(pattern, english, block, depth)
                        break
            if translated is not None:
                changed = changed or translated != block
                result.append(translated)
                index = end
                break
    return "\n".join(result) if changed else None


def _translate_template(pattern, english: str, text: str, depth: int) -> str:
    """Modèle reconnu : valeurs traduites à leur tour, puis texte anglais."""
    groups = [_translate(group, depth + 1) for group in pattern.match(text).groups()]
    try:
        return english.format(*groups)
    except (IndexError, KeyError, ValueError):
        return text


def source_text(widget) -> str:
    """Texte français d'origine d'un libellé ou d'un bouton (pour la logique du code)."""
    source = getattr(widget, "_texte_source", None)
    return source if source is not None else widget.text()


# --- Enveloppes des classes Qt ----------------------------------------------------

def _first_text(args: tuple, kwargs: dict, key: str = "text"):
    """Traduit le premier argument texte (les données d'un élément ne sont pas touchées)."""
    args = list(args)
    source = None
    for index, value in enumerate(args):
        if isinstance(value, str):
            source = value
            args[index] = tr(value)
            break
    else:
        if isinstance(kwargs.get(key), str):
            source = kwargs[key]
            kwargs = dict(kwargs, **{key: tr(source)})
    return tuple(args), kwargs, source


def _wrap_init(cls, attribute: str = "_texte_source") -> None:
    original = cls.__init__

    def __init__(self, *args, **kwargs):
        args, kwargs, source = _first_text(args, kwargs)
        original(self, *args, **kwargs)
        if source is not None and not getattr(self, "_texte_gere", False):
            setattr(self, attribute, source)

    __init__._language_wrapped = True
    cls.__init__ = __init__


def _wrap_setter(cls, name: str, attribute: str) -> None:
    original = getattr(cls, name)

    def setter(self, text, *args, **kwargs):
        if isinstance(text, str):
            if not getattr(self, "_texte_gere", False) or attribute != "_texte_source":
                setattr(self, attribute, text)
            text = tr(text)
        return original(self, text, *args, **kwargs)

    setter._language_wrapped = True
    setattr(cls, name, setter)


def _wrap_combo() -> None:
    add_item, insert_item = QComboBox.addItem, QComboBox.insertItem
    set_item_text, add_items = QComboBox.setItemText, QComboBox.addItems

    def addItem(self, *args, **kwargs):
        args, kwargs, source = _first_text(args, kwargs)
        add_item(self, *args, **kwargs)
        if source is not None:
            self.setItemData(self.count() - 1, source, SOURCE_ROLE)

    def insertItem(self, index, *args, **kwargs):
        args, kwargs, source = _first_text(args, kwargs)
        insert_item(self, index, *args, **kwargs)
        if source is not None:
            self.setItemData(index, source, SOURCE_ROLE)

    def setItemText(self, index, text):
        if isinstance(text, str):
            self.setItemData(index, text, SOURCE_ROLE)
            text = tr(text)
        set_item_text(self, index, text)

    def addItems(self, texts):
        start = self.count()
        texts = list(texts)
        add_items(self, [tr(text) for text in texts])
        for offset, text in enumerate(texts):
            self.setItemData(start + offset, text, SOURCE_ROLE)

    for function in (addItem, insertItem, setItemText, addItems):
        function._language_wrapped = True
    QComboBox.addItem, QComboBox.insertItem = addItem, insertItem
    QComboBox.setItemText, QComboBox.addItems = setItemText, addItems


def _wrap_table_items() -> None:
    item_init, item_set_text = QTableWidgetItem.__init__, QTableWidgetItem.setText
    set_labels = QTableWidget.setHorizontalHeaderLabels

    def __init__(self, *args, **kwargs):
        args, kwargs, source = _first_text(args, kwargs)
        item_init(self, *args, **kwargs)
        if source is not None:
            self.setData(SOURCE_ROLE, source)

    def setText(self, text):
        if isinstance(text, str):
            self.setData(SOURCE_ROLE, text)
            text = tr(text)
        item_set_text(self, text)

    def setHorizontalHeaderLabels(self, labels):
        labels = list(labels)
        set_labels(self, [tr(label) for label in labels])
        for column, label in enumerate(labels):
            item = self.horizontalHeaderItem(column)
            if item is not None:
                item.setData(SOURCE_ROLE, label)

    for function in (__init__, setText, setHorizontalHeaderLabels):
        function._language_wrapped = True
    QTableWidgetItem.__init__, QTableWidgetItem.setText = __init__, setText
    QTableWidget.setHorizontalHeaderLabels = setHorizontalHeaderLabels


def _wrap_dialogs() -> None:
    """QMessageBox et QFileDialog : titre, texte, filtre de fichiers."""

    def message(original):
        def call(parent, title, text, *args, **kwargs):
            return original(parent, tr(title), tr(text), *args, **kwargs)
        call._language_wrapped = True
        return staticmethod(call)

    for name in ("question", "information", "warning", "critical"):
        setattr(QMessageBox, name, message(getattr(QMessageBox, name)))
    _wrap_setter(QMessageBox, "setText", "_texte_source")
    _wrap_setter(QMessageBox, "setInformativeText", "_info_source")

    def file_dialog(original):
        def call(parent=None, caption="", directory="", filter="", *args, **kwargs):
            return original(parent, tr(caption), directory, tr(filter), *args, **kwargs)
        call._language_wrapped = True
        return staticmethod(call)

    for name in ("getOpenFileName", "getSaveFileName"):
        setattr(QFileDialog, name, file_dialog(getattr(QFileDialog, name)))

    existing = QFileDialog.getExistingDirectory

    def get_existing_directory(parent=None, caption="", *args, **kwargs):
        return existing(parent, tr(caption), *args, **kwargs)

    QFileDialog.getExistingDirectory = staticmethod(get_existing_directory)


def _wrap_pyqtgraph() -> None:
    """Graphes : libellés d'axe, textes et légendes ; nombres des graduations."""
    try:
        import pyqtgraph as pg
    except ImportError:
        return

    set_label = pg.AxisItem.setLabel

    def setLabel(self, text=None, *args, **kwargs):
        if isinstance(text, str):
            self._texte_source = text
            text = tr(text)
        return set_label(self, text, *args, **kwargs)

    pg.AxisItem.setLabel = setLabel

    set_ticks = pg.AxisItem.setTicks

    def setTicks(self, ticks):
        self._graduations_source = ticks
        if ticks is not None and _current == LANGUAGE_EN:
            ticks = [
                [(value, english_decimals(label) if isinstance(label, str) else label)
                 for value, label in level]
                for level in ticks
            ]
        return set_ticks(self, ticks)

    pg.AxisItem.setTicks = setTicks

    # TextItem.__init__ passe par setText / setHtml : les envelopper suffit.
    text_set, text_html = pg.TextItem.setText, pg.TextItem.setHtml

    def text_item_set_text(self, text, *args, **kwargs):
        if isinstance(text, str):
            self._texte_source = text
            self._html_source = None
            text = tr(text)
        return text_set(self, text, *args, **kwargs)

    def text_item_set_html(self, html):
        if isinstance(html, str):
            self._html_source = html
            html = tr(html)
        return text_html(self, html)

    pg.TextItem.setText = text_item_set_text
    pg.TextItem.setHtml = text_item_set_html

    add_item = pg.LegendItem.addItem

    def legend_add_item(self, item, name):
        source = name if isinstance(name, str) else None
        add_item(self, item, tr(name) if source else name)
        if source is not None and self.items:
            self.items[-1][1]._texte_source = source

    pg.LegendItem.addItem = legend_add_item
    _wrap_tick_strings()


def wrap_tick_strings() -> None:
    """À rappeler après l'import des pages : leurs classes d'axes sont alors connues."""
    _wrap_tick_strings()


def _wrap_tick_strings() -> None:
    """Graduations calculées (tickStrings) : point décimal en anglais, toutes classes d'axes."""
    try:
        import pyqtgraph as pg
    except ImportError:
        return
    classes, pending = [], [pg.AxisItem]
    while pending:
        cls = pending.pop()
        classes.append(cls)
        pending.extend(cls.__subclasses__())
    for cls in classes:
        method = cls.__dict__.get("tickStrings")
        if method is None or getattr(method, "_language_wrapped", False):
            continue

        def make(original):
            def tickStrings(self, values, scale, spacing):
                strings = original(self, values, scale, spacing)
                if _current == LANGUAGE_EN:
                    return [english_decimals(text) for text in strings]
                return strings
            tickStrings._language_wrapped = True
            return tickStrings

        cls.tickStrings = make(method)


def install_hooks() -> None:
    """Enveloppe une seule fois les classes Qt qui portent du texte."""
    if getattr(QLabel.__init__, "_language_wrapped", False):
        return
    for cls in (QLabel, QPushButton, QCheckBox, QRadioButton):
        _wrap_init(cls)
    _wrap_setter(QLabel, "setText", "_texte_source")
    _wrap_setter(QAbstractButton, "setText", "_texte_source")
    _wrap_setter(QWidget, "setToolTip", "_infobulle_source")
    _wrap_setter(QWidget, "setWindowTitle", "_titre_source")
    for cls in (QLineEdit, QTextEdit, QPlainTextEdit):
        _wrap_setter(cls, "setPlaceholderText", "_indication_source")
    _wrap_combo()
    _wrap_table_items()
    _wrap_dialogs()
    _wrap_pyqtgraph()


# --- Changement de langue en direct ------------------------------------------------

def _retranslate_widget(widget: QWidget) -> None:
    """Remet le texte d'origine d'un widget : les enveloppes le traduisent."""
    accessible_name = getattr(widget, "_accessible_name_source", None)
    if accessible_name is not None:
        widget.setAccessibleName(tr(accessible_name))
    accessible_description = getattr(widget, "_accessible_description_source", None)
    if accessible_description is not None:
        widget.setAccessibleDescription(tr(accessible_description))
    # Infobulle lue d'abord : setText de certains libellés la remplace par le texte seul.
    tip = getattr(widget, "_infobulle_source", None)
    if isinstance(widget, (QLabel, QAbstractButton)) and not isinstance(widget, QMessageBox):
        source = getattr(widget, "_texte_source", None)
        if source is not None:
            widget.setText(source)
    if tip is not None:
        widget.setToolTip(tip)
    title = getattr(widget, "_titre_source", None)
    if title is not None:
        widget.setWindowTitle(title)
    hint = getattr(widget, "_indication_source", None)
    if hint is not None:
        widget.setPlaceholderText(hint)
    if isinstance(widget, QComboBox):
        for index in range(widget.count()):
            source = widget.itemData(index, SOURCE_ROLE)
            if isinstance(source, str):
                widget.setItemText(index, source)
    elif isinstance(widget, QTableWidget):
        for column in range(widget.columnCount()):
            header = widget.horizontalHeaderItem(column)
            if header is not None and isinstance(header.data(SOURCE_ROLE), str):
                header.setText(header.data(SOURCE_ROLE))
            for row in range(widget.rowCount()):
                item = widget.item(row, column)
                if item is not None and isinstance(item.data(SOURCE_ROLE), str):
                    item.setText(item.data(SOURCE_ROLE))
                if item is not None:
                    source = item.data(ACCESSIBLE_SOURCE_ROLE)
                    if isinstance(source, (tuple, list)) and len(source) == 2:
                        item.setData(Qt.AccessibleTextRole,
                                     f"{tr(source[0])} : {source[1]}")
                    elif isinstance(source, (tuple, list)) and len(source) == 3:
                        unit = f" {source[1]}" if source[1] else ""
                        item.setData(Qt.AccessibleTextRole,
                                     f"{tr(source[0])}{unit} : {source[2]}")
    elif isinstance(widget, QAbstractSpinBox):
        widget.setLocale(locale())


def _retranslate_graphs(widgets) -> None:
    """Graphes pyqtgraph : axes, textes, étiquettes de traits, légendes et graduations."""
    try:
        import pyqtgraph as pg
    except ImportError:
        return
    for widget in widgets:
        if not isinstance(widget, pg.GraphicsView):
            continue
        scene = widget.scene()
        if scene is None:
            continue
        for item in scene.items():
            if isinstance(item, pg.AxisItem):
                source = getattr(item, "_texte_source", None)
                if source is not None:
                    item.labelText = tr(source)
                    item._updateLabel()
                    # pyqtgraph ne recentre le titre d'axe qu'au redimensionnement
                    item.resizeEvent()
                ticks = getattr(item, "_graduations_source", None)
                if ticks is not None:
                    item.setTicks(ticks)
                item.picture = None
                item.update()
            elif isinstance(item, pg.InfLineLabel):
                item.valueChanged()
            elif isinstance(item, pg.TextItem):
                html = getattr(item, "_html_source", None)
                source = getattr(item, "_texte_source", None)
                if html:
                    item.setHtml(html)
                elif source is not None:
                    item.setText(source)
            elif isinstance(item, pg.LabelItem):
                source = getattr(item, "_texte_source", None)
                if source is not None:
                    item.setText(tr(source))


def apply_language_live(code: str) -> str:
    """Change de langue pendant que l'interface tourne : aucune fenêtre n'est reconstruite."""
    from PySide6.QtWidgets import QApplication

    previous = _current
    language = set_language(code)
    QLocale.setDefault(locale())
    app = QApplication.instance()
    if app is None or language == previous:
        return language
    install_hooks()
    _wrap_tick_strings()
    widgets = app.allWidgets()
    windows = [window for window in app.topLevelWidgets() if window.isVisible()]
    app.setOverrideCursor(Qt.WaitCursor)
    for window in windows:
        window.setUpdatesEnabled(False)
    try:
        for widget in widgets:
            _retranslate_widget(widget)
        _retranslate_graphs(widgets)
        for widget in app.allWidgets():
            refresh = getattr(widget, "refresh_language", None)
            if callable(refresh):
                refresh()
    finally:
        for window in windows:
            window.setUpdatesEnabled(True)
            window.update()
        app.restoreOverrideCursor()
    return language


install_hooks()
