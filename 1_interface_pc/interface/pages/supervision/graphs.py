"""Supervision : réunit les quatre parties des graphes (axes, données, construction, état)."""

from .graph_axes import SupervisionGraphAxesMixin
from .graph_data import SupervisionGraphDataMixin
from .graph_layout import SupervisionGraphLayoutMixin
from .graph_state import SupervisionGraphStateMixin


class SupervisionGraphs(
    SupervisionGraphStateMixin,
    SupervisionGraphLayoutMixin,
    SupervisionGraphAxesMixin,
    SupervisionGraphDataMixin,
):
    """Méthodes graphiques réparties par responsabilité."""
