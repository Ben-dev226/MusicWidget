"""Dossiers de données (hors du dossier d'installation, cf. cahier §9.3)."""
import os
import sys
from pathlib import Path

from core.version import APP_NAME


def data_dir() -> Path:
    override = os.environ.get("MUSICWIDGET_DATA")
    if override:
        root = Path(override)
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
    else:
        root = Path.home() / ".local" / "share" / APP_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def sub_dir(name: str) -> Path:
    path = data_dir() / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "resources" / name
