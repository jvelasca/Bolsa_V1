"""Punto de entrada del lanzador Qt. No arranca APP ni BD al abrir."""

from __future__ import annotations

import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from bolsa_launcher.icons import launcher_icon
from bolsa_launcher.paths import AGENT_LOGS_DIR, LOCK_FILE
from bolsa_launcher.theme import apply_theme
from bolsa_launcher.ui_main import MainWindow
from bolsa_launcher.version import LAUNCHER_NAME


def main() -> int:
    AGENT_LOGS_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setApplicationName(LAUNCHER_NAME)
    app.setOrganizationName("Bolsa V1")
    apply_theme(app)
    icon = launcher_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    lock = QLockFile(str(LOCK_FILE))
    lock.setStaleLockTime(10_000)
    if not lock.tryLock(100):
        QMessageBox.warning(None, LAUNCHER_NAME, "El lanzador ya está abierto.")
        return 1
    window = MainWindow()
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()
    code = app.exec()
    lock.unlock()
    return int(code)


if __name__ == "__main__":
    raise SystemExit(main())
