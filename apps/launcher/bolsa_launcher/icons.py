"""Carga del icono del lanzador."""

from __future__ import annotations

from PySide6.QtGui import QIcon

from bolsa_launcher.paths import ICON_ICO, ICON_PNG


def launcher_icon() -> QIcon:
    for path in (ICON_ICO, ICON_PNG):
        if path.exists():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return QIcon()
