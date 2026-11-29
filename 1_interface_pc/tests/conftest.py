"""Réglages communs des tests : Qt sans écran, et le dossier du projet dans le chemin."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
