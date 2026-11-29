"""Couleurs et styles de l’interface."""

import re
import sys
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon


# theme.py est rangé dans interface/ : la racine du projet est le dossier parent.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
# Photo de l'équipe et logos : vrais fichiers dans assets/prive/ (jamais publiés sur
# GitHub, voir .gitignore) ; sinon images neutres de même nom dans assets/.
PRIVATE_ASSETS_DIR = ASSETS_DIR / "prive"


def team_asset(name: str) -> Path:
    """Image d'équipe : version privée si elle est présente, sinon version neutre."""
    private = PRIVATE_ASSETS_DIR / name
    return private if private.exists() else ASSETS_DIR / name


LOGO_PATH = team_asset("logo_principal.png")
SHELL_ECO_IMAGE_PATH = team_asset("image_barre_laterale.png")
EMECOT_IMAGE_PATH = team_asset("fond_checklist.jpeg")
DROP_DOWN_ARROW_DARK_PATH = ASSETS_DIR / "dropdown_arrow_dark.svg"
SPIN_UP_ARROW_WHITE_PATH = ASSETS_DIR / "spin_up_white.svg"
SPIN_DOWN_ARROW_WHITE_PATH = ASSETS_DIR / "spin_down_white.svg"
CHECK_ICON_PATH = ASSETS_DIR / "check.svg"
RADIO_CHECKED_PATH = ASSETS_DIR / "radio_checked.svg"
RADIO_UNCHECKED_PATH = ASSETS_DIR / "radio_unchecked.svg"


FONT_FAMILY = "Segoe UI"


class Typography:
    """Échelle commune aux vues, reprise de la Supervision existante (tailles en px)."""

    TITLE_SIZE = 12
    TITLE_WEIGHT = 800
    PANEL_TITLE_SIZE = 11
    PANEL_TITLE_WEIGHT = 850
    BODY_SIZE = 10
    INPUT_WEIGHT = 650
    CAPTION_SIZE = 9
    CAPTION_WEIGHT = 500
    TABLE_HEADER_SIZE = 9
    TABLE_HEADER_WEIGHT = 750
    VALUE_SIZE = 16
    VALUE_WEIGHT = 760
    BUTTON_SIZE = 10
    BUTTON_WEIGHT = 800
    # QFont utilise des points, contrairement aux feuilles de style Qt.
    AXIS_TICK_PT = 9


def blend_color(color: str, background: str, factor: float) -> str:
    """Interpole une couleur #RRGGBB vers un fond (pastilles clignotantes)."""
    ratio = max(0.0, min(1.0, factor))
    color = color.lstrip("#")
    background = background.lstrip("#")

    def channel(index: int) -> int:
        """Interpole une composante (R, G ou B) entre le fond et la couleur."""
        start = int(background[index : index + 2], 16)
        end = int(color[index : index + 2], 16)
        return round(start + (end - start) * ratio)

    return "#{:02x}{:02x}{:02x}".format(channel(0), channel(2), channel(4))


def lighter_color(color: str) -> str:
    """Eclaircit une couleur, utilisé pour le contour des marqueurs de curseur."""
    return QColor(color).lighter(150).name()


class ThemeColor(str):
    """Couleur du thème qui garde son nom (« Colors.DARK_TEXT ») : retrouvée après un
    changement de thème.

    C'est une chaîne ordinaire pour Qt (QColor, mkPen, qtawesome). Écrite dans une
    feuille de style (f-string), elle laisse un commentaire CSS invisible
    « #ECF7FF/*Colors.DARK_TEXT*/ » : le changement de thème la remplace sur place.
    """

    def __new__(cls, value: str, token: str) -> "ThemeColor":
        color = str.__new__(cls, value)
        color.token = token
        return color

    def __format__(self, spec: str) -> str:
        if spec:
            return format(str.__str__(self), spec)
        return f"{str.__str__(self)}/*{self.token}*/"


# Curseur des graphes : ligne et cadre blancs, identiques sur toutes les pages.
CURSOR_COLOR = "#FFFFFF"
# Étiquette du curseur sans fond (pinceau invisible).
CURSOR_TOOLTIP_BACKGROUND = None
CURSOR_MARKER_SIZE = 6


class Colors:
    """Palette visuelle utilisée par toute l'interface."""

    TEXT = "#0E2440"
    BLUE = "#1A7DC8"
    BLUE_DARK = "#0B3A75"
    GREEN = "#0E9F57"
    ORANGE = "#E08600"
    RED = "#D92D20"

    DARK_BACKGROUND = "#020A13"
    DARK_PANEL = "#061726"
    DARK_PANEL_ALT = "#081E31"
    DARK_PANEL_SOFT = "#0B253B"
    DARK_BORDER = "#234967"
    DARK_BORDER_SOFT = "#16324C"
    DARK_TEXT = "#ECF7FF"
    DARK_SUBTITLE = "#9FB8D0"
    DARK_MUTED = "#6F8AA5"
    DARK_INPUT = "#071522"
    DARK_GRID = "#18344E"
    DARK_BLUE = "#2EA8FF"
    DARK_CYAN = "#26E4FF"
    DARK_SIDEBAR = "#061726"
    DARK_SIDEBAR_HOVER = "#0B2A44"
    DARK_SIDEBAR_SELECTED = "#073B66"
    DARK_SUCCESS_BG = "#082D1B"
    DARK_SUCCESS_BORDER = "#24A15A"
    DARK_DANGER_BG = "#351115"
    DARK_DANGER_BORDER = "#E5484D"

    # États : vert normal, orange alerte, rouge défaut, gris inconnu, cyan info.
    STATE_NORMAL = GREEN
    STATE_WARNING = ORANGE
    STATE_CRITICAL = "#FF4D4D"
    STATE_UNAVAILABLE = "#7F97AC"
    STATE_INFO = "#26E4FF"

    # Connu mais inactif : plus clair que « indisponible ».
    STATE_OFF = "#9FB8D0"
    # Attention sans défaut (ex. frein serré) : jamais en rouge.
    STATE_ATTENTION = "#F2A93B"

    PILL_IDLE_BORDER = "#31485E"
    PILL_IDLE_TEXT = "#7F97AC"
    PILL_IDLE_LED = "#3D566E"

    # Couleurs de détail des pages et dialogues (valeurs du thème foncé ;
    # le thème clair les remplace par _LIGHT_VALUES plus bas).
    # Graphes pyqtgraph
    GRAPH_CANVAS = "#031723"
    GRAPH_GRID_MAJOR = "#1B6B77"
    GRAPH_GRID_MINOR = "#114258"
    GRAPH_EVENT_MARKER = "#ECE8DD"
    GRAPH_LEGEND_BORDER = "#8FB8D1"
    CURSOR_TEXT = "#F8FBFF"
    # Jauges et cartes de mesure
    GAUGE_TRACK = "#18334D"
    GAUGE_ZERO = "#9FB8D0"
    # Bandeau, barre de commandes, barre latérale
    BAR_GRADIENT_START = "#04111E"
    SIDEBAR_GRADIENT_START = "#04101D"
    SELECTED_GRADIENT_END = "#0A4C7F"
    SELECTION_TEXT = "#FFFFFF"
    ON_ACCENT = "#FFFFFF"
    CONNECTED_TEXT = "#B6FF4D"
    DISCONNECTED_TEXT = "#FFB3AE"
    TOOLBAR_GROUP_BG = "#05111D"
    TOOLBAR_GROUP_BORDER = "#2F4D67"
    START_ICON = "#7ED957"
    STOP_ICON = "#FF4D4D"
    START_BG = "#0A2F1E"
    START_BORDER = "#1E9B55"
    START_TEXT = "#BFFFD7"
    PAUSE_BG = "#071F38"
    PAUSE_TEXT = "#88CBFF"
    STOP_BG = "#321116"
    STOP_BORDER = "#B13A43"
    STOP_TEXT = "#FF8A8F"
    DISABLED_BG = "#0B1824"
    DISABLED_BORDER = "#1D3145"
    DISABLED_TEXT = "#71879B"
    # Boutons des dialogues
    PRIMARY_BUTTON = "#2796E6"
    PRIMARY_BUTTON_HOVER = "#0B5FA5"
    PRIMARY_BUTTON_HOVER_BORDER = "#FFFFFF"
    DANGER_BUTTON_BG = "#241925"
    DANGER_BUTTON_BORDER = "#C05C64"
    DANGER_BUTTON_TEXT = "#FFE5E7"
    DANGER_HOVER_TEXT = "#FFFFFF"
    INFO_BOX_BG = "#071F38"
    INFO_BOX_BORDER = "#145A8C"
    INPUT_DISABLED_BG = "#06111C"
    # Supervision : panneaux, cases à cocher, flèches des boîtes
    PANEL_GRADIENT_END = "#07192A"
    MESSAGE_ROW_BG = "#071B2B"
    LABEL_SOFT = "#A8C6DD"
    CHECKBOX_BORDER = "#3B6B8D"
    CHECKBOX_BG = "#061522"
    CHECKBOX_HOVER_BORDER = "#35B9FF"
    CHECKBOX_CHECKED_BG = "#0A3150"
    CHECKBOX_CHECKED_BORDER = "#55C7FF"
    SPIN_BUTTON_BG = "#0B3155"
    APPLY_GRADIENT_START = "#1268D8"
    APPLY_HOVER = "#0B55B8"
    # Analyse : tableau
    TABLE_ALTERNATE = "#082034"
    TABLE_GROUP = "#0B2B46"
    # Aide
    # Vérification avant essai (preflight)
    PREFLIGHT_PANEL_MID = "#051727"
    PREFLIGHT_DATE = "#BFE8FF"
    PREFLIGHT_ROW = "#041220"
    PREFLIGHT_ROW_OK = "#073A23"
    PREFLIGHT_CHECK_FILL = "#073A23"
    PREFLIGHT_CHECK_BG = "#030D18"
    PREFLIGHT_CHECK_OK = "#22C55E"
    PREFLIGHT_PENDING = "#FACC15"
    PREFLIGHT_PENDING_BORDER = "#F59E0B"
    PREFLIGHT_LAUNCH_START = "#064E2B"
    PREFLIGHT_LAUNCH_END = "#0B7A3D"
    GEAR_BODY_CENTER = "#0A2A45"
    GEAR_BODY_MIDDLE = "#061829"
    GEAR_BODY_EDGE = "#04101D"
    GEAR_HUB_LIGHT = "#0B3152"
    GEAR_HUB_DARK = "#020B15"


class SeriesColors:
    """Une couleur par grandeur, partagée par cartes, légendes, courbes et tableau."""

    # Mécanique
    TORQUE = "#2E90FF"
    SPEED = "#A855F7"
    TEMPERATURE = "#FF3B30"

    # Tensions (indigo pour se distinguer de la puissance électrique)
    BATTERY_VOLTAGE = "#6C7BFF"
    MOTOR_VOLTAGE = "#14E0C8"

    # Courants (teintes écartées de l'orange du rendement)
    BATTERY_CURRENT = "#FF4FA3"
    MOTOR_CURRENT = "#D4E157"

    # Puissances
    ELECTRICAL_POWER = "#35D6F4"
    MECHANICAL_POWER = "#22C55E"
    BATTERY_POWER = "#5B6CFF"
    MOTOR_POWER = "#A3E635"
    # Grandeur dérivée, sans carte de mesure : élec moins méca.
    LOSSES = "#D92D3F"

    # Ratios et consignes
    EFFICIENCY = "#F5A93B"
    SETPOINT = "#94A3B8"
    COMMAND = "#64748B"

    # Axes : couleur de la courbe s'il est dédié, teinte de famille s'il est partagé.
    VOLTAGE_AXIS = "#4FD2FF"
    POWER_AXIS = "#86E0A0"
    # Aires du bilan de puissance, format #AARRGGBB (alpha en premier).
    MECHANICAL_AREA = "#C81E6E2C"
    LOSSES_AREA = "#C863202A"


# Clé de mesure → couleur : seul endroit qui les associe.
SERIES_COLOR_BY_KEY = {
    "TOR": SeriesColors.TORQUE,
    "SPD": SeriesColors.SPEED,
    "TEMP": SeriesColors.TEMPERATURE,
    "BAT_VOLT": SeriesColors.BATTERY_VOLTAGE,
    "MOT_VOLT": SeriesColors.MOTOR_VOLTAGE,
    "BAT_CURR": SeriesColors.BATTERY_CURRENT,
    "MOT_CURR": SeriesColors.MOTOR_CURRENT,
    "ELEC_PWR": SeriesColors.ELECTRICAL_POWER,
    "MECH_PWR": SeriesColors.MECHANICAL_POWER,
    "BAT_PWR": SeriesColors.BATTERY_POWER,
    "MOT_PWR": SeriesColors.MOTOR_POWER,
    "EFF": SeriesColors.EFFICIENCY,
    "SLOPE": SeriesColors.SETPOINT,
    "PWM": SeriesColors.COMMAND,
}


class Spacing:
    """Valeurs simples pour garder des espacements cohérents."""

    HEADER_HEIGHT = 90
    # Hauteur pour deux lignes de texte dans les pastilles d'état.
    TOOLBAR_HEIGHT = 56
    PILL_HEIGHT = 32
    SIDEBAR_WIDTH = 124
    SIDEBAR_COLLAPSED_WIDTH = 48
    RADIUS = 8


# Thèmes de l'interface (page Paramètres, « Affichage »). Les noms DARK_* restent
# ceux du code : le thème clair change seulement leurs valeurs.
THEME_DARK = "dark"
THEME_LIGHT = "light"
THEME_LABELS = {THEME_DARK: "Foncé", THEME_LIGHT: "Clair"}

_DARK_VALUES = {
    name: value for name, value in vars(Colors).items() if name.isupper()
}

_LIGHT_VALUES = {
    "DARK_BACKGROUND": "#EEF2F7",
    "DARK_PANEL": "#FFFFFF",
    "DARK_PANEL_ALT": "#F4F7FB",
    "DARK_PANEL_SOFT": "#E8EEF5",
    "DARK_BORDER": "#AFC0D2",
    "DARK_BORDER_SOFT": "#D3DCE6",
    "DARK_TEXT": "#0B1B2B",
    "DARK_SUBTITLE": "#3F5872",
    "DARK_MUTED": "#5A6F84",
    "DARK_INPUT": "#F7F9FC",
    "DARK_GRID": "#D9E2EC",
    "DARK_BLUE": "#1F6FD1",
    "DARK_CYAN": "#0B6E8E",
    "DARK_SIDEBAR": "#FFFFFF",
    "DARK_SIDEBAR_HOVER": "#E3ECF6",
    "DARK_SIDEBAR_SELECTED": "#D6E6F8",
    "DARK_SUCCESS_BG": "#E3F5EA",
    "DARK_SUCCESS_BORDER": "#2E9E5B",
    "DARK_DANGER_BG": "#FBE5E6",
    "DARK_DANGER_BORDER": "#D93A40",
    "STATE_INFO": "#0B6E8E",
    "STATE_OFF": "#5A6F84",
    "STATE_UNAVAILABLE": "#7A8A99",
    "PILL_IDLE_BORDER": "#B8C6D4",
    "PILL_IDLE_TEXT": "#5A6F84",
    "PILL_IDLE_LED": "#B8C6D4",
    "STATE_ATTENTION": "#C47A06",
    "GRAPH_CANVAS": "#FFFFFF",
    "GRAPH_GRID_MAJOR": "#B9CBDB",
    "GRAPH_GRID_MINOR": "#E3EAF2",
    "GRAPH_EVENT_MARKER": "#5A6F84",
    "GRAPH_LEGEND_BORDER": "#5A6F84",
    "CURSOR_TEXT": "#0B1B2B",
    "GAUGE_TRACK": "#DCE4EE",
    "GAUGE_ZERO": "#5A6F84",
    "BAR_GRADIENT_START": "#FFFFFF",
    "SIDEBAR_GRADIENT_START": "#F4F7FB",
    "SELECTED_GRADIENT_END": "#C2DAF4",
    "SELECTION_TEXT": "#0B1B2B",
    "CONNECTED_TEXT": "#1E7B34",
    "DISCONNECTED_TEXT": "#B42318",
    "TOOLBAR_GROUP_BG": "#FFFFFF",
    "TOOLBAR_GROUP_BORDER": "#AFC0D2",
    "START_ICON": "#2E9E3E",
    "STOP_ICON": "#D92D20",
    "START_BG": "#E3F5EA",
    "START_BORDER": "#2E9E5B",
    "START_TEXT": "#14532D",
    "PAUSE_BG": "#E3EEFB",
    "PAUSE_TEXT": "#1F5FAF",
    "STOP_BG": "#FBE5E6",
    "STOP_BORDER": "#D93A40",
    "STOP_TEXT": "#A61B22",
    "DISABLED_BG": "#EEF2F7",
    "DISABLED_BORDER": "#D3DCE6",
    "DISABLED_TEXT": "#8A9AAB",
    "PRIMARY_BUTTON": "#1F6FD1",
    "PRIMARY_BUTTON_HOVER": "#174F96",
    "PRIMARY_BUTTON_HOVER_BORDER": "#0B3A75",
    "DANGER_BUTTON_BG": "#FBE5E6",
    "DANGER_BUTTON_BORDER": "#D93A40",
    "DANGER_BUTTON_TEXT": "#A61B22",
    "DANGER_HOVER_TEXT": "#7F1D1D",
    "INFO_BOX_BG": "#E3EEFB",
    "INFO_BOX_BORDER": "#9DC1E8",
    "INPUT_DISABLED_BG": "#EEF2F7",
    "PANEL_GRADIENT_END": "#F4F7FB",
    "MESSAGE_ROW_BG": "#F4F7FB",
    "LABEL_SOFT": "#3F5872",
    "CHECKBOX_BORDER": "#8DA3B8",
    "CHECKBOX_BG": "#FFFFFF",
    "CHECKBOX_HOVER_BORDER": "#1F6FD1",
    "CHECKBOX_CHECKED_BG": "#1F6FD1",
    "CHECKBOX_CHECKED_BORDER": "#1F6FD1",
    "SPIN_BUTTON_BG": "#E3ECF6",
    "APPLY_GRADIENT_START": "#1F6FD1",
    "APPLY_HOVER": "#174F96",
    "TABLE_ALTERNATE": "#F4F7FB",
    "TABLE_GROUP": "#E3ECF6",
    "PREFLIGHT_PANEL_MID": "#F8FAFD",
    "PREFLIGHT_DATE": "#1F5FAF",
    "PREFLIGHT_ROW": "#FFFFFF",
    "PREFLIGHT_ROW_OK": "#DDF3E5",
    "PREFLIGHT_CHECK_FILL": "#16A34A",
    "PREFLIGHT_CHECK_BG": "#FFFFFF",
    "PREFLIGHT_CHECK_OK": "#16A34A",
    "PREFLIGHT_PENDING": "#A16207",
    "PREFLIGHT_PENDING_BORDER": "#D97706",
    "PREFLIGHT_LAUNCH_START": "#CDEFD9",
    "PREFLIGHT_LAUNCH_END": "#A8E2BE",
    "GEAR_BODY_CENTER": "#FFFFFF",
    "GEAR_BODY_MIDDLE": "#EEF3F9",
    "GEAR_BODY_EDGE": "#DCE6F0",
    "GEAR_HUB_LIGHT": "#E3ECF6",
    "GEAR_HUB_DARK": "#C9D7E6",
}

# Courbes : teintes plus soutenues sur le fond blanc du thème clair.
_SERIES_DARK_VALUES = {
    name: value for name, value in vars(SeriesColors).items() if name.isupper()
}

_SERIES_LIGHT_VALUES = {
    "TORQUE": "#1F6FD1",
    "SPEED": "#8B3FD9",
    "TEMPERATURE": "#D92D20",
    "BATTERY_VOLTAGE": "#4F5BD5",
    "MOTOR_VOLTAGE": "#0D9488",
    "BATTERY_CURRENT": "#DB2777",
    "MOTOR_CURRENT": "#84A00A",
    "ELECTRICAL_POWER": "#0891B2",
    "MECHANICAL_POWER": "#16A34A",
    "BATTERY_POWER": "#4655E0",
    "MOTOR_POWER": "#65A30D",
    "LOSSES": "#C81E3A",
    "EFFICIENCY": "#D97706",
    "SETPOINT": "#64748B",
    "COMMAND": "#475569",
    "VOLTAGE_AXIS": "#0284C7",
    "POWER_AXIS": "#15803D",
    "MECHANICAL_AREA": "#8C86D9A0",
    "LOSSES_AREA": "#8CF2A7AE",
}

# Clé de mesure → nom de l'attribut SeriesColors (sert à reconstruire le dict).
_SERIES_ATTRIBUTE_BY_KEY = {
    "TOR": "TORQUE",
    "SPD": "SPEED",
    "TEMP": "TEMPERATURE",
    "BAT_VOLT": "BATTERY_VOLTAGE",
    "MOT_VOLT": "MOTOR_VOLTAGE",
    "BAT_CURR": "BATTERY_CURRENT",
    "MOT_CURR": "MOTOR_CURRENT",
    "ELEC_PWR": "ELECTRICAL_POWER",
    "MECH_PWR": "MECHANICAL_POWER",
    "BAT_PWR": "BATTERY_POWER",
    "MOT_PWR": "MOTOR_POWER",
    "EFF": "EFFICIENCY",
    "SLOPE": "SETPOINT",
    "PWM": "COMMAND",
}


def rgba(color: str, alpha: int) -> str:
    """Couleur #RRGGBB du thème → « rgba(r, g, b, a) » pour une feuille de style.

    Une couleur du thème laisse son nom en commentaire : recalculée au changement de thème.
    """
    qcolor = QColor(str.__str__(color))
    text = f"rgba({qcolor.red()}, {qcolor.green()}, {qcolor.blue()}, {int(alpha)})"
    token = getattr(color, "token", None)
    return f"{text}/*rgba:{token}:{int(alpha)}*/" if token else text


def qcolor(color: str, alpha: int = 255) -> QColor:
    """Couleur #RRGGBB du thème avec transparence, pour le dessin (QPainter)."""
    value = QColor(color)
    value.setAlpha(int(alpha))
    return value

_current_theme = THEME_DARK


def current_theme() -> str:
    """Thème en service (« dark » ou « light »)."""
    return _current_theme


def apply_theme(name: str) -> str:
    """Choisit le thème : valeurs de Colors, SeriesColors, curseur et flèches.

    Au démarrage, avant de construire les fenêtres. Pendant que l'interface
    tourne, passer par apply_theme_live(), qui recolore aussi les fenêtres ouvertes.
    """
    global _current_theme, CURSOR_COLOR, LOGO_PATH, SHELL_ECO_IMAGE_PATH
    global SPIN_UP_ARROW_WHITE_PATH, SPIN_DOWN_ARROW_WHITE_PATH, DROP_DOWN_ARROW_DARK_PATH

    theme = THEME_LIGHT if name == THEME_LIGHT else THEME_DARK
    values = dict(_DARK_VALUES)
    if theme == THEME_LIGHT:
        values.update(_LIGHT_VALUES)
    for attribute, value in values.items():
        setattr(Colors, attribute, ThemeColor(value, f"Colors.{attribute}"))

    series_values = dict(_SERIES_DARK_VALUES)
    if theme == THEME_LIGHT:
        series_values.update(_SERIES_LIGHT_VALUES)
    for attribute, value in series_values.items():
        setattr(SeriesColors, attribute, ThemeColor(value, f"SeriesColors.{attribute}"))
    # Même dict (modifié sur place) : les pages qui l'ont importé le voient.
    for key, attribute in _SERIES_ATTRIBUTE_BY_KEY.items():
        SERIES_COLOR_BY_KEY[key] = getattr(SeriesColors, attribute)

    light = theme == THEME_LIGHT
    LOGO_PATH = team_asset("logo_principal_light.png" if light else "logo_principal.png")
    SHELL_ECO_IMAGE_PATH = team_asset(
        "image_barre_laterale_light.png" if light else "image_barre_laterale.png"
    )
    CURSOR_COLOR = ThemeColor("#0B1B2B" if light else "#FFFFFF", "theme.CURSOR_COLOR")
    SPIN_UP_ARROW_WHITE_PATH = ASSETS_DIR / ("spin_up_dark.svg" if light else "spin_up_white.svg")
    SPIN_DOWN_ARROW_WHITE_PATH = ASSETS_DIR / ("spin_down_dark.svg" if light else "spin_down_white.svg")
    DROP_DOWN_ARROW_DARK_PATH = ASSETS_DIR / (
        "dropdown_arrow_light.svg" if light else "dropdown_arrow_dark.svg"
    )
    _current_theme = theme
    return theme


def graph_tabs_style() -> str:
    """Onglets des zones de graphes (#GraphTab) : les mêmes en Supervision et en Analyse.

    Même allure que les boutons de la barre de commandes (fond dégradé, bordure,
    coins arrondis, texte gras 11 px) ; l'onglet choisi prend le style du bouton
    actif (fond bleuté, bordure bleue).
    """
    return f"""
        #GraphTab {{
            background-color: qlineargradient(
                x1: 0, y1: 0, x2: 0, y2: 1,
                stop: 0 {Colors.DARK_PANEL_SOFT},
                stop: 1 {Colors.DARK_INPUT}
            );
            border: 1px solid {Colors.DARK_BORDER_SOFT};
            border-radius: {Spacing.RADIUS}px;
            color: {Colors.DARK_TEXT};
            font-size: 11px;
            font-weight: 700;
            padding: 0 14px;
            min-height: 24px;
            max-height: 24px;
        }}

        #GraphTab:hover {{
            background-color: {Colors.DARK_SIDEBAR_HOVER};
            border-color: {Colors.DARK_BLUE};
        }}

        #GraphTab:checked {{
            background-color: {Colors.PAUSE_BG};
            border-color: {Colors.DARK_BLUE};
            color: {Colors.PAUSE_TEXT};
        }}
    """


def spin_buttons_style(selector: str, button_height: int = 11, button_width: int = 18) -> str:
    """Flèches haut / bas des champs numériques : les mêmes dans toute l'interface.

    Modèle : les champs de Paramètres. Un bloc à droite du champ, fond légèrement
    teinté, coins arrondis côté extérieur, survol bleuté, petites flèches du thème ;
    flèches masquées quand le champ est verrouillé.
    selector : sélecteur du champ (« #CommandSpin »). button_height : moitié de la
    hauteur intérieure du champ (11 px pour Paramètres, 14 px pour un champ de 30 px).
    Le champ lui-même garde à droite une marge d'au moins button_width + 4 px.
    """
    up, down = SPIN_UP_ARROW_WHITE_PATH.as_posix(), SPIN_DOWN_ARROW_WHITE_PATH.as_posix()
    return f"""
        {selector}::up-button {{
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: {button_width}px;
            height: {button_height}px;
            margin: 1px 1px 0 0;
            border-left: 1px solid {Colors.DARK_BORDER};
            border-bottom: 1px solid {Colors.DARK_BORDER};
            border-top-right-radius: 4px;
            background-color: {Colors.DARK_PANEL_SOFT};
        }}
        {selector}::down-button {{
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: {button_width}px;
            height: {button_height}px;
            margin: 0 1px 1px 0;
            border-left: 1px solid {Colors.DARK_BORDER};
            border-bottom-right-radius: 4px;
            background-color: {Colors.DARK_PANEL_SOFT};
        }}
        {selector}::up-button:hover, {selector}::down-button:hover {{
            background-color: {Colors.DARK_SIDEBAR_SELECTED};
        }}
        {selector}::up-arrow {{ image: url({up}); width: 7px; height: 4px; }}
        {selector}::down-arrow {{ image: url({down}); width: 7px; height: 4px; }}
        {selector}::up-arrow:disabled, {selector}::down-arrow:disabled {{ image: none; }}
    """


def button_role_styles(
    primary: tuple[str, ...] = (),
    secondary: tuple[str, ...] = (),
    neutral: tuple[str, ...] = (),
    danger: tuple[str, ...] = (),
    font_size: int = Typography.BUTTON_SIZE,
    font_weight: int = Typography.BUTTON_WEIGHT,
    radius: int = 6,
    padding: str = "0 12px",
) -> str:
    """Style des boutons par rôle, le même dans toutes les pages (référence : la Supervision).

    primary   : action principale, dégradé bleu (« Appliquer », « Enregistrer et envoyer »)
    secondary : action secondaire, contour bleu (« Appliquer » des Paramètres, diagnostic)
    neutral   : outil, fond neutre (« Effacer », « Importer », « Actualiser »)
    danger    : suppression, contour rouge (« Supprimer » d'un essai)

    Chaque groupe est une liste de noms d'objets Qt (sans « # »). Les couleurs sont
    lues au moment de l'appel : le thème doit être choisi avant.
    """

    def selector(names: tuple[str, ...], state: str = "") -> str:
        return ", ".join(f"#{name}{state}" for name in names)

    every = (*primary, *secondary, *neutral, *danger)
    if not every:
        return ""
    rules = [
        f"""
        {selector(every)} {{
            border-radius: {radius}px;
            font-size: {font_size}px;
            font-weight: {font_weight};
            padding: {padding};
        }}"""
    ]
    if primary:
        rules.append(f"""
        {selector(primary)} {{
            background-color: qlineargradient(
                x1: 0, y1: 0, x2: 1, y2: 0,
                stop: 0 {Colors.APPLY_GRADIENT_START},
                stop: 1 {Colors.DARK_BLUE}
            );
            border: 1px solid {Colors.DARK_BLUE};
            color: {Colors.ON_ACCENT};
        }}
        {selector(primary, ":hover")} {{
            background-color: {Colors.APPLY_HOVER};
        }}""")
    if secondary:
        rules.append(f"""
        {selector(secondary)} {{
            background-color: {Colors.DARK_INPUT};
            border: 1px solid {Colors.DARK_BLUE};
            color: {Colors.DARK_BLUE};
        }}
        {selector(secondary, ":hover")} {{
            background-color: {Colors.DARK_SIDEBAR_HOVER};
        }}""")
    if neutral:
        rules.append(f"""
        {selector(neutral)} {{
            background-color: {Colors.DARK_INPUT};
            border: 1px solid {Colors.DARK_BORDER_SOFT};
            color: {Colors.DARK_TEXT};
        }}
        {selector(neutral, ":hover")} {{
            background-color: {Colors.SPIN_BUTTON_BG};
            border-color: {Colors.DARK_BLUE};
        }}""")
    if danger:
        rules.append(f"""
        {selector(danger)} {{
            background-color: {Colors.DARK_INPUT};
            border: 1px solid {Colors.DANGER_BUTTON_BORDER};
            color: {Colors.STOP_TEXT};
        }}
        {selector(danger, ":hover")} {{
            background-color: {Colors.DARK_DANGER_BG};
            border-color: {Colors.DARK_DANGER_BORDER};
        }}""")
    rules.append(f"""
        {selector(every, ":disabled")} {{
            background-color: {Colors.DISABLED_BG};
            border: 1px solid {Colors.DISABLED_BORDER};
            color: {Colors.DISABLED_TEXT};
        }}""")
    return "\n".join(rules)


def build_global_stylesheet() -> str:
    """Style de base commun à l'application.

    Il ne dépend pas du thème (police, couleur de texte par défaut) : un changement de
    thème n'a pas à le réappliquer, ce qui repolirait toute l'interface (environ 1 s).
    Le fond de la fenêtre principale est celui de sa zone centrale (#CentralWidget).
    """
    return f"""
        QWidget {{
            font-family: "{FONT_FAMILY}", Arial, sans-serif;
            color: {Colors.TEXT};
        }}
    """


# --- Changement de thème en direct (sans redémarrer l'interface) -------------------

# Flèches des listes et des boîtes à flèches : un fichier par thème.
_ARROW_FILES = (
    ("spin_up_white.svg", "spin_up_dark.svg"),
    ("spin_down_white.svg", "spin_down_dark.svg"),
    ("dropdown_arrow_dark.svg", "dropdown_arrow_light.svg"),
)
# Noms du thème importés par « from interface.theme import ... » dans les autres modules.
_THEME_MODULE_NAMES = (
    "LOGO_PATH",
    "SHELL_ECO_IMAGE_PATH",
    "CURSOR_COLOR",
    "SPIN_UP_ARROW_WHITE_PATH",
    "SPIN_DOWN_ARROW_WHITE_PATH",
    "DROP_DOWN_ARROW_DARK_PATH",
)
_COLOR_TOKEN = re.compile(r"#[0-9A-Fa-f]{3,8}/\*((?:Colors|SeriesColors|theme)\.\w+)\*/")
_RGBA_TOKEN = re.compile(r"rgba\([^)]*\)/\*rgba:([\w.]+):(\d+)\*/")
# Icônes qtawesome colorées par le thème : nom et couleurs, pour les redessiner.
_ICON_SPECS: "OrderedDict[int, tuple]" = OrderedDict()
_PIXMAP_SPECS: "OrderedDict[int, tuple]" = OrderedDict()
_MAX_ICON_SPECS = 6000


def theme_color(token: str) -> str:
    """Valeur actuelle d'une couleur nommée (« Colors.DARK_TEXT »)."""
    owner, _, name = token.partition(".")
    if owner == "theme":
        return globals()[name]
    return getattr({"Colors": Colors, "SeriesColors": SeriesColors}[owner], name)


def recolor(value):
    """Couleur du thème → sa valeur dans le thème en service ; autre valeur inchangée.

    Parcourt aussi les dict, listes et tuples (modifiés sur place s'ils le peuvent).
    """
    return _recolor(value, depth=0)


def _recolor(value, depth: int):
    token = getattr(value, "token", None) if isinstance(value, str) else None
    if token is not None:
        try:
            return theme_color(token)
        except (AttributeError, KeyError):
            return value
    if depth >= 4:
        return value
    if isinstance(value, dict) and len(value) <= 2000:
        for key, item in list(value.items()):
            new = _recolor(item, depth + 1)
            if new is not item:
                value[key] = new
        return value
    if isinstance(value, list) and len(value) <= 2000:
        for index, item in enumerate(value):
            new = _recolor(item, depth + 1)
            if new is not item:
                value[index] = new
        return value
    if isinstance(value, tuple) and len(value) <= 200:
        items = tuple(_recolor(item, depth + 1) for item in value)
        if any(new is not old for new, old in zip(items, value)):
            return type(value)(*items) if hasattr(value, "_fields") else items
    return value


def restyle(text: str) -> str:
    """Feuille de style ou texte HTML : couleurs nommées et flèches du thème en service."""
    if not text:
        return text
    if "/*" in text:
        text = _COLOR_TOKEN.sub(lambda match: f"{theme_color(match.group(1))}", text)
        text = _RGBA_TOKEN.sub(
            lambda match: rgba(theme_color(match.group(1)), int(match.group(2))), text
        )
    light = _current_theme == THEME_LIGHT
    for dark_file, light_file in _ARROW_FILES:
        old, new = (dark_file, light_file) if light else (light_file, dark_file)
        if old in text:
            text = text.replace(old, new)
    return text


def _remember(registry: OrderedDict, key: int, spec: tuple) -> None:
    registry[key] = spec
    registry.move_to_end(key)
    while len(registry) > _MAX_ICON_SPECS:
        registry.popitem(last=False)


class _ThemedIcon(QIcon):
    """Icône qtawesome qui garde son nom et sa couleur (redessinée au changement de thème)."""

    def __init__(self, icon: QIcon, spec: tuple) -> None:
        super().__init__(icon)
        self._theme_spec = spec
        _remember(_ICON_SPECS, self.cacheKey(), spec)

    def pixmap(self, *args, **kwargs):
        image = super().pixmap(*args, **kwargs)
        _remember(_PIXMAP_SPECS, image.cacheKey(), (self._theme_spec, args, kwargs))
        return image


def _has_theme_color(value, depth: int = 0) -> bool:
    if isinstance(value, str):
        return getattr(value, "token", None) is not None
    if depth < 3 and isinstance(value, (list, tuple)):
        return any(_has_theme_color(item, depth + 1) for item in value)
    if depth < 3 and isinstance(value, dict):
        return any(_has_theme_color(item, depth + 1) for item in value.values())
    return False


def _track_qtawesome_icons() -> None:
    """qtawesome.icon garde le nom et la couleur des icônes colorées par le thème."""
    try:
        import qtawesome
    except ImportError:
        return
    original = qtawesome.icon
    if getattr(original, "_theme_tracked", False):
        return

    def icon(*args, **kwargs):
        made = original(*args, **kwargs)
        if not _has_theme_color(args) and not _has_theme_color(kwargs):
            return made
        return _ThemedIcon(made, (original, args, kwargs))

    icon._theme_tracked = True
    icon.__doc__ = original.__doc__
    qtawesome.icon = icon


def _rebuild_icon(spec: tuple) -> QIcon:
    original, args, kwargs = spec
    args = tuple(_recolor(list(args), 0))
    kwargs = dict(_recolor(dict(kwargs), 0))
    return _ThemedIcon(original(*args, **kwargs), (original, args, kwargs))


def _refresh_icons(widgets) -> None:
    """Boutons, libellés et listes : icônes du thème redessinées dans leurs nouvelles couleurs."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel

    for widget in widgets:
        if isinstance(widget, QAbstractButton):
            spec = _ICON_SPECS.get(widget.icon().cacheKey())
            if spec is not None:
                widget.setIcon(_rebuild_icon(spec))
        elif isinstance(widget, QLabel):
            image = widget.pixmap()
            if image is not None and not image.isNull():
                found = _PIXMAP_SPECS.get(image.cacheKey())
                if found is not None:
                    spec, args, kwargs = found
                    widget.setPixmap(_rebuild_icon(spec).pixmap(*args, **kwargs))
        elif isinstance(widget, QComboBox):
            for index in range(widget.count()):
                spec = _ICON_SPECS.get(widget.itemIcon(index).cacheKey())
                if spec is not None:
                    widget.setItemIcon(index, _rebuild_icon(spec))


def _our_modules() -> list:
    """Modules de l'interface (pas les bibliothèques)."""
    prefixes = ("interface.", "communication.", "configuration.", "storage.", "services.")
    return [
        module for name, module in list(sys.modules.items())
        if module is not None and name.startswith(prefixes) and name != __name__
    ]


def _refresh_python_objects(widgets) -> None:
    """Couleurs gardées dans les modules, les classes et les fenêtres : mises à jour."""
    for module in _our_modules():
        namespace = vars(module)
        for name in _THEME_MODULE_NAMES:
            if name in namespace and namespace[name] is not globals()[name]:
                namespace[name] = globals()[name]
        for name, value in list(namespace.items()):
            if name.startswith("__"):
                continue
            if isinstance(value, type) and value.__module__ == module.__name__:
                for attribute, item in list(vars(value).items()):
                    if attribute.startswith("__"):
                        continue
                    new = _recolor(item, 0)
                    if new is not item:
                        try:
                            setattr(value, attribute, new)
                        except (AttributeError, TypeError):
                            pass
            else:
                new = _recolor(value, 0)
                if new is not value:
                    namespace[name] = new
    for widget in widgets:
        attributes = getattr(widget, "__dict__", None)
        if not attributes:
            continue
        for attribute, item in list(attributes.items()):
            new = _recolor(item, 0)
            if new is not item:
                setattr(widget, attribute, new)


def apply_theme_live(name: str) -> str:
    """Change de thème pendant que l'interface tourne : aucune fenêtre n'est reconstruite.

    1. valeurs du thème (apply_theme) ;
    2. couleurs gardées dans les modules, classes et fenêtres (ThemeColor) ;
    3. feuilles de style et textes HTML de chaque fenêtre (commentaires de couleur) ;
    4. icônes qtawesome redessinées ;
    5. refresh_theme() des pages qui en ont un (graphes pyqtgraph, tableaux).
    """
    from PySide6.QtWidgets import QApplication

    previous = _current_theme
    theme = apply_theme(name)
    app = QApplication.instance()
    if app is None or theme == previous:
        return theme

    # Environ 0,5 s : sablier, et aucun dessin intermédiaire (pas de scintillement).
    app.setOverrideCursor(Qt.WaitCursor)
    windows = [window for window in app.topLevelWidgets() if window.isVisible()]
    for window in windows:
        window.setUpdatesEnabled(False)
    try:
        _apply_theme_to_widgets(app)
    finally:
        for window in windows:
            window.setUpdatesEnabled(True)
            window.update()
        app.restoreOverrideCursor()
    return theme


def _apply_theme_to_widgets(app) -> None:
    """Étapes 2 à 5 de apply_theme_live, sur toutes les fenêtres de l'application."""
    from PySide6.QtWidgets import QLabel

    widgets = app.allWidgets()
    _refresh_python_objects(widgets)
    global_sheet = build_global_stylesheet()
    if global_sheet != app.styleSheet():
        app.setStyleSheet(global_sheet)
    for widget in widgets:
        sheet = widget.styleSheet()
        if sheet:
            new_sheet = restyle(sheet)
            if new_sheet != sheet:
                widget.setStyleSheet(new_sheet)
        if isinstance(widget, QLabel):
            # Texte français d'origine s'il est gardé (interface/i18n/language.py) : la
            # traduction est refaite par setText.
            text = getattr(widget, "_texte_source", None) or widget.text()
            if "/*" in text:
                new_text = restyle(text)
                if new_text != text:
                    widget.setText(new_text)
    _refresh_icons(widgets)
    for widget in app.allWidgets():
        refresh = getattr(widget, "refresh_theme", None)
        if callable(refresh):
            refresh()


_track_qtawesome_icons()
# Couleurs nommées dès l'import (thème foncé par défaut, main.py choisit ensuite).
apply_theme(_current_theme)
