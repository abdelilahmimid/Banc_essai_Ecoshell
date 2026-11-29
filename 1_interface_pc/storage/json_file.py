"""Écriture JSON atomique : un échec conserve le fichier précédent."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_json(path: Path, data: object) -> None:
    """Écrit dans un temporaire voisin, puis remplace la destination complète."""
    payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=f".{target.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
