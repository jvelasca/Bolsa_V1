"""Punto de entrada del lanzador Qt. No arranca APP ni BD al abrir."""

from __future__ import annotations

import faulthandler
import os
import sys
import threading
import traceback
from datetime import datetime, timezone

from PySide6.QtCore import QLockFile, QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QMessageBox

from bolsa_launcher.crashlog import set_crash_handle, write_crash
from bolsa_launcher.icons import launcher_icon
from bolsa_launcher.paths import AGENT_LOGS_DIR, CRASH_LOG, LOCK_FILE
from bolsa_launcher.theme import apply_theme
from bolsa_launcher.ui_main import MainWindow
from bolsa_launcher.version import LAUNCHER_NAME, LAUNCHER_VERSION

_CRASH_HANDLE = None


def _install_crash_logging() -> None:
    global _CRASH_HANDLE
    AGENT_LOGS_DIR.mkdir(parents=True, exist_ok=True)
    _CRASH_HANDLE = CRASH_LOG.open("a", encoding="utf-8")
    set_crash_handle(_CRASH_HANDLE)
    stamp = datetime.now(timezone.utc).isoformat()
    pyside = "desconocida"
    qt = "desconocida"
    try:
        from PySide6 import __version__ as pyside_version
        from PySide6.QtCore import qVersion

        pyside = str(pyside_version)
        qt = str(qVersion())
    except Exception:  # noqa: BLE001 — la cabecera no debe impedir el arranque
        pass
    write_crash(
        f"--- launcher start {stamp} version={LAUNCHER_VERSION} pid={os.getpid()} "
        f"python={sys.version.split()[0]} pyside={pyside} qt={qt} ---"
    )
    faulthandler.enable(file=_CRASH_HANDLE, all_threads=True)

    def _excepthook(exc_type, exc, tb) -> None:
        write_crash("".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _excepthook

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        write_crash(
            "".join(
                traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)
            )
        )

    threading.excepthook = _thread_hook

    def _qt_handler(mode: QtMsgType, _context, message: str) -> None:
        write_crash(f"Qt {mode}: {message}")

    qInstallMessageHandler(_qt_handler)


def main() -> int:
    _install_crash_logging()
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
