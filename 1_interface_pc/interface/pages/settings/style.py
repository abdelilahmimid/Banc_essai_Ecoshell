"""Paramètres : feuille de style de la page."""

from interface import theme as theme_module
from interface.theme import Colors, Spacing, Typography, button_role_styles


class SettingsStyleMixin:
    def _apply_style(self) -> None:
        """Applique la feuille de style de la page (couleurs du thème en service).

        Rôle des boutons, comme dans la Supervision : dégradé bleu = action
        principale, contour bleu = action secondaire, fond neutre = outil.
        """
        combo_arrow = theme_module.DROP_DOWN_ARROW_DARK_PATH.as_posix()
        buttons = button_role_styles(
            primary=("SettingsSaveButton",),
            secondary=("SettingsApplyButton",),
            neutral=("SettingsNeutralButton",),
        )
        self.setStyleSheet(
            f"""
            #SettingsPage, #SettingsContent, #SettingsScroll {{
                background-color: {Colors.DARK_BACKGROUND};
                font-size: {Typography.BODY_SIZE}px;
            }}

            #SettingsSection, #SettingsActions {{
                background-color: {Colors.DARK_PANEL};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #SettingsSection QLabel, #SettingsActions QLabel {{
                background-color: transparent;
            }}

            #SettingsZone {{
                background-color: {Colors.DARK_BACKGROUND};
                border: 1px solid {Colors.DARK_BORDER_SOFT};
                border-radius: {Spacing.RADIUS}px;
            }}

            #SettingsZoneHeader {{
                background-color: transparent;
                border: none;
            }}

            #SettingsZoneHeader QLabel {{
                background-color: transparent;
                border: none;
            }}

            #ZoneTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TITLE_SIZE}px;
                font-weight: {Typography.TITLE_WEIGHT};
            }}

            #ZoneNote {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
            }}

            #SectionNote {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
                border: none;
            }}

            #SectionWarning {{
                color: {Colors.STATE_WARNING};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: 650;
                border: none;
            }}

            #SectionTitle {{
                color: {Colors.DARK_TEXT};
                font-size: {Typography.TITLE_SIZE}px;
                font-weight: {Typography.TITLE_WEIGHT};
                border: none;
            }}

            #FieldLabel {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
                border: none;
            }}

            #FieldUnit {{
                color: {Colors.DARK_MUTED};
                font-size: {Typography.CAPTION_SIZE}px;
                border: none;
            }}

            #StripCaption {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: 650;
                border: none;
            }}

            #TableHeader {{
                color: {Colors.DARK_MUTED};
                font-size: {Typography.TABLE_HEADER_SIZE}px;
                font-weight: {Typography.TABLE_HEADER_WEIGHT};
                border: none;
            }}

            #FieldReadonly {{
                color: {Colors.DARK_MUTED};
                font-size: {Typography.BODY_SIZE}px;
                font-style: italic;
                border: none;
            }}

            #MegaFieldState {{
                color: {Colors.DARK_MUTED};
                font-size: {Typography.BODY_SIZE}px;
                border: none;
            }}

            #MegaFieldState[state="ok"] {{
                color: {Colors.STATE_NORMAL};
            }}

            #MegaFieldState[state="different"] {{
                color: {Colors.STATE_WARNING};
                font-weight: 700;
            }}

            #SettingsField {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                border-radius: 5px;
                color: {Colors.DARK_TEXT};
                font-size: {Typography.BODY_SIZE}px;
                padding: 0 6px;
                selection-background-color: {Colors.DARK_SIDEBAR_SELECTED};
                selection-color: {Colors.SELECTION_TEXT};
            }}

            #SettingsField:hover {{
                border-color: {Colors.DARK_BLUE};
            }}

            #SettingsField:focus {{
                border: 1px solid {Colors.DARK_CYAN};
            }}

            #SettingsField:disabled {{
                background-color: {Colors.INPUT_DISABLED_BG};
                color: {Colors.DARK_MUTED};
                border-color: {Colors.DARK_BORDER_SOFT};
            }}

            QDoubleSpinBox#SettingsField, QSpinBox#SettingsField {{
                padding: 0 22px 0 6px;
            }}

            {theme_module.spin_buttons_style("#SettingsField")}

            #SettingsField[compact="true"]::up-button,
            #SettingsField[compact="true"]::down-button {{
                height: 9px;
            }}


            QComboBox#SettingsField::drop-down {{
                border: none;
                width: 20px;
            }}

            QComboBox#SettingsField::down-arrow {{
                image: url({combo_arrow});
                width: 9px;
                height: 6px;
            }}

            QComboBox#SettingsField QAbstractItemView {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                color: {Colors.DARK_TEXT};
                selection-background-color: {Colors.DARK_SIDEBAR_SELECTED};
                selection-color: {Colors.SELECTION_TEXT};
                outline: none;
            }}

            #SettingsStatusSaved, #SettingsStatusDirty {{
                font-size: {Typography.BODY_SIZE}px;
                font-weight: 750;
                border: none;
            }}

            #SettingsStatusSaved {{ color: {Colors.STATE_NORMAL}; }}
            #SettingsStatusDirty {{ color: {Colors.STATE_WARNING}; }}

            #SettingsSyncOk, #SettingsSyncWarning, #SettingsSyncBusy, #SettingsSyncIdle {{
                font-size: {Typography.BODY_SIZE}px;
                font-weight: 650;
                border: none;
            }}

            #SettingsSyncOk {{ color: {Colors.STATE_NORMAL}; }}
            #SettingsSyncWarning {{ color: {Colors.STATE_WARNING}; }}
            #SettingsSyncBusy {{ color: {Colors.STATE_INFO}; }}
            #SettingsSyncIdle {{ color: {Colors.STATE_UNAVAILABLE}; }}

            {buttons}

            #SettingsSaveButton {{
                padding: 0 16px;
            }}

            #SettingsNeutralButton:checked {{
                border-color: {Colors.STATE_ATTENTION};
                color: {Colors.STATE_ATTENTION};
            }}

            #SectionIcon, #SectionInfo {{
                border: none;
            }}

            #SectionMegaBadge {{
                background-color: {Colors.DARK_SIDEBAR_SELECTED};
                border: 1px solid {Colors.DARK_CYAN};
                border-radius: 8px;
                color: {Colors.DARK_CYAN};
                font-size: 10px;
                font-weight: 700;
                padding: 0 7px;
                max-height: 16px;
            }}

            #SubsectionTitle {{
                color: {Colors.DARK_CYAN};
                font-size: {Typography.PANEL_TITLE_SIZE}px;
                font-weight: {Typography.PANEL_TITLE_WEIGHT};
                border: none;
                padding-top: 1px;
            }}

            #SettingsSeparator {{
                background-color: {Colors.DARK_BORDER_SOFT};
                border: none;
            }}

            #HistoryRow {{
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
                border: none;
                border-bottom: 1px solid {Colors.DARK_BORDER_SOFT};
                padding: 2px 0;
            }}

            #SettingsSegmentLeft, #SettingsSegmentMiddle, #SettingsSegmentRight {{
                background-color: {Colors.DARK_INPUT};
                border: 1px solid {Colors.DARK_BORDER};
                color: {Colors.DARK_SUBTITLE};
                font-size: {Typography.BODY_SIZE}px;
                font-weight: {Typography.BUTTON_WEIGHT};
                padding: 0 12px;
            }}

            #SettingsSegmentLeft {{
                border-top-left-radius: 6px;
                border-bottom-left-radius: 6px;
            }}

            #SettingsSegmentMiddle, #SettingsSegmentRight {{
                border-left: none;
            }}

            #SettingsSegmentRight {{
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
            }}

            #SettingsSegmentLeft:hover, #SettingsSegmentMiddle:hover,
            #SettingsSegmentRight:hover {{
                color: {Colors.DARK_TEXT};
            }}

            #SettingsSegmentLeft:checked, #SettingsSegmentMiddle:checked,
            #SettingsSegmentRight:checked {{
                background-color: {Colors.DARK_BLUE};
                border-color: {Colors.DARK_BLUE};
                color: {Colors.ON_ACCENT};
            }}

            #SettingsSegmentLeft:disabled, #SettingsSegmentMiddle:disabled,
            #SettingsSegmentRight:disabled {{
                background-color: {Colors.INPUT_DISABLED_BG};
                border-color: {Colors.DARK_BORDER_SOFT};
                color: {Colors.DARK_MUTED};
            }}

            #SettingsSegmentLeft:checked:disabled, #SettingsSegmentMiddle:checked:disabled,
            #SettingsSegmentRight:checked:disabled {{
                background-color: {Colors.DARK_PANEL_SOFT};
                border-color: {Colors.DARK_BORDER};
                color: {Colors.DARK_SUBTITLE};
            }}
            """
        )
