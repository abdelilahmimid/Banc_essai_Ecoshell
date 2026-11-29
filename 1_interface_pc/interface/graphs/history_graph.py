"""Graphe d'archive à deux axes : vitesse/consigne et puissance batterie."""

import math

import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from interface.display_format import nice_scale
from interface.theme import Colors, FONT_FAMILY, SeriesColors, Typography
from interface.i18n.language import set_accessibility_text


class HistoryGraph(pg.PlotWidget):
    def __init__(self):
        super().__init__()
        set_accessibility_text(
            self,
            name="Vitesse et consommation d’un essai",
            description="Abscisse : temps en secondes. Vitesse et consigne à gauche ; puissance batterie à droite.",
        )
        self.setMinimumSize(300, 100)
        self.setMenuEnabled(False)
        self.hideButtons()
        self.showGrid(x=True, y=True, alpha=0.2)
        self.setLabel("bottom", "Temps (s)")
        plot = self.getPlotItem()
        plot.showAxis("right")
        self.power_view = pg.ViewBox()
        plot.scene().addItem(self.power_view)
        plot.getAxis("right").linkToView(self.power_view)
        self.power_view.setXLink(plot.vb)
        plot.vb.sigResized.connect(self._align_views)
        self.speed_curve = self.plot([], [], name="Vitesse")
        self.setpoint_curve = self.plot([], [], name="Consigne")
        self.power_curve = pg.PlotDataItem([], [], name="Puissance batterie")
        self.power_view.addItem(self.power_curve)
        self.legend = plot.addLegend(offset=(10, 3), labelTextSize=f"{Typography.BODY_SIZE}px", colCount=3)
        self.legend.addItem(self.speed_curve, "Vitesse")
        self.legend.addItem(self.power_curve, "Puissance batterie")
        self.legend.addItem(self.setpoint_curve, "Consigne")
        # Réserve une ligne hors de la zone des courbes pour la légende.
        plot.setTitle(" ")
        plot.layout.setRowFixedHeight(0, 28)
        self.legend.setParentItem(plot)
        self.legend.anchor(itemPos=(0.5, 0), parentPos=(0.5, 0), offset=(0, 0))
        for curve in (self.speed_curve, self.power_curve, self.setpoint_curve):
            curve.setDownsampling(auto=True, method="peak")
            curve.setClipToView(True)
        self._unit = "km/h"
        self.refresh_theme()

    def _align_views(self):
        self.power_view.setGeometry(self.getViewBox().sceneBoundingRect())
        self.power_view.linkedViewChanged(self.getViewBox(), self.power_view.XAxis)

    def set_samples(self, samples, unit="km/h"):
        self._unit = unit
        times = [point["time"] for point in samples]
        for curve, key in ((self.speed_curve, "SPEED"), (self.power_curve, "BAT_PWR"),
                           (self.setpoint_curve, "SETPOINT")):
            curve.setData(times, [point.get(key, math.nan) for point in samples], connect="finite")
            curve.setVisible(any(key in point for point in samples))
        self.setLabel("left", f"Vitesse ({unit})", color=Colors.DARK_SUBTITLE)
        self.enableAutoRange()
        self.power_view.enableAutoRange()
        for view, axis_name, keys in ((self.getViewBox(), "left", ("SPEED", "SETPOINT")),
                                      (self.power_view, "right", ("BAT_PWR",))):
            values = [point[key] for point in samples for key in keys
                      if key in point and math.isfinite(point[key])]
            scale = nice_scale(min(0, min(values, default=0)), max(values, default=1) * 1.1)
            view.setYRange(scale.minimum, scale.maximum, padding=0)
            self.getAxis(axis_name).setTicks(scale.ticks())
        self._align_views()

    def refresh_theme(self):
        self.setBackground(Colors.DARK_INPUT)
        self.speed_curve.setPen(pg.mkPen(Colors.DARK_CYAN, width=2))
        self.power_curve.setPen(pg.mkPen(SeriesColors.BATTERY_POWER, width=2))
        self.setpoint_curve.setPen(pg.mkPen(Colors.STATE_ATTENTION, width=2, style=Qt.DashLine))
        for name in ("left", "right", "bottom"):
            axis = self.getAxis(name)
            axis.setPen(pg.mkPen(Colors.DARK_BORDER))
            axis.setTextPen(pg.mkPen(Colors.DARK_SUBTITLE))
            axis.setStyle(tickFont=QFont(FONT_FAMILY, Typography.AXIS_TICK_PT))
        self.setLabel("left", f"Vitesse ({self._unit})", color=Colors.DARK_SUBTITLE)
        self.setLabel("right", "Puissance batterie (W)", color=Colors.DARK_SUBTITLE)
        self.setLabel("bottom", "Temps (s)", color=Colors.DARK_SUBTITLE)
        for sample, label in self.legend.items:
            label.setText(label.text, color=sample.item.opts["pen"].color().name())
            sample.update()
