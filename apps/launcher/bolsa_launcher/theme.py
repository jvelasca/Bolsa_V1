"""Tema visual oscuro y colorido del lanzador."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

BG = "#0b0f14"
CARD = "#121821"
MUTED = "#1a2230"
BORDER = "#243044"
TEXT = "#e8edf4"
TEXT_MUTED = "#8b98a8"
PRIMARY = "#14b8a6"
PRIMARY_DARK = "#0f766e"
SUCCESS = "#22c55e"
WARN = "#f59e0b"
DANGER = "#ef4444"
INFO = "#38bdf8"
VIOLET = "#a78bfa"
GOLD = "#fbbf24"

STYLESHEET = f"""
QMainWindow, QDialog, QMessageBox {{
    background: {BG};
    color: {TEXT};
    font-family: "Segoe UI", "Segoe UI Variable", sans-serif;
    font-size: 13px;
}}
QWidget {{
    color: {TEXT};
    font-family: "Segoe UI", "Segoe UI Variable", sans-serif;
}}
QMenuBar {{
    background: #0e141c;
    color: {TEXT};
    border-bottom: 1px solid {BORDER};
    padding: 4px 8px;
    font-weight: 600;
}}
QMenuBar::item {{
    background: transparent;
    padding: 6px 12px;
    border-radius: 8px;
}}
QMenuBar::item:selected {{
    background: {MUTED};
    color: {PRIMARY};
}}
QMenu {{
    background: {CARD};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 7px 18px;
    border-radius: 7px;
}}
QMenu::item:selected {{
    background: #16343a;
    color: {PRIMARY};
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 4px 8px;
}}
QToolBar {{
    background: #0e141c;
    border: none;
    border-bottom: 1px solid {BORDER};
    spacing: 8px;
    padding: 8px 12px;
}}
QToolButton {{
    background: {MUTED};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 8px 12px 8px 10px;
    font-weight: 700;
    min-height: 22px;
}}
QToolButton:hover {{
    border-color: {PRIMARY};
    background: #1d2a3c;
}}
QToolButton:pressed {{
    background: #13202c;
}}
QToolButton:disabled {{
    color: #5b6775;
    background: #141a22;
    border-color: #1d2633;
}}
QToolButton#btnStart {{
    background: #0f766e;
    border-color: #2dd4bf;
    color: #ecfeff;
}}
QToolButton#btnStart:hover {{ background: #14b8a6; color: #042f2e; }}
QToolButton#btnStop {{
    background: #7f1d1d;
    border-color: #f87171;
    color: #fee2e2;
}}
QToolButton#btnStop:hover {{ background: #b91c1c; }}
QToolButton#btnRestart {{
    background: #78350f;
    border-color: #fbbf24;
    color: #fef3c7;
}}
QToolButton#btnRestart:hover {{ background: #b45309; }}
QToolButton#btnOpen {{
    background: #0c4a6e;
    border-color: #38bdf8;
    color: #e0f2fe;
}}
QToolButton#btnOpen:hover {{ background: #0369a1; }}
QToolButton#btnUpdate {{
    background: #4c1d95;
    border-color: #c4b5fd;
    color: #ede9fe;
}}
QToolButton#btnUpdate:hover {{ background: #6d28d9; }}
QToolButton#btnDb {{
    background: #134e4a;
    border-color: #5eead4;
    color: #ccfbf1;
}}
QToolButton#btnDb:hover {{ background: #0f766e; }}
QStatusBar {{
    background: #0e141c;
    color: {TEXT_MUTED};
    border-top: 1px solid {BORDER};
    min-height: 32px;
}}
QStatusBar QLabel {{
    padding: 3px 8px;
    border-radius: 8px;
    font-weight: 700;
}}
QTabWidget::pane {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 14px;
    top: -1px;
    padding: 8px;
}}
QTabBar::tab {{
    background: {MUTED};
    color: {TEXT_MUTED};
    border: 1px solid {BORDER};
    border-bottom: none;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    padding: 8px 16px;
    margin-right: 4px;
    font-weight: 700;
    letter-spacing: 0.4px;
}}
QTabBar::tab:selected {{
    background: {CARD};
    color: {PRIMARY};
    border-color: {PRIMARY};
}}
QTabBar::tab:hover {{
    color: {TEXT};
    background: #1d2a3c;
}}
QPlainTextEdit {{
    background: #0a1017;
    color: #d7e2ee;
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 10px;
    selection-background-color: #134e4a;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
}}
QTableWidget {{
    background: #0a1017;
    alternate-background-color: #101722;
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 12px;
    gridline-color: #1c2736;
    selection-background-color: #134e4a;
    selection-color: {TEXT};
}}
QHeaderView::section {{
    background: #15202c;
    color: {PRIMARY};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 8px;
    font-weight: 700;
}}
QTableWidget::item {{
    padding: 6px;
}}
QPushButton {{
    background: {MUTED};
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 8px 16px 8px 12px;
    font-weight: 700;
    min-height: 20px;
}}
QPushButton:hover {{
    border-color: {PRIMARY};
    background: #1d2a3c;
}}
QPushButton:pressed {{
    background: #13202c;
}}
QPushButton#btnPrimary {{
    background: #0f766e;
    border-color: #2dd4bf;
    color: #ecfeff;
}}
QPushButton#btnPrimary:hover {{
    background: #14b8a6;
    color: #042f2e;
}}
QPushButton#btnInfo {{
    background: #0c4a6e;
    border-color: #38bdf8;
    color: #e0f2fe;
}}
QPushButton#btnWarn {{
    background: #78350f;
    border-color: #fbbf24;
    color: #fef3c7;
}}
QLabel#heroTitle {{
    color: {TEXT};
    font-size: 22px;
    font-weight: 800;
}}
QLabel#heroSubtitle {{
    color: {TEXT_MUTED};
    font-size: 12px;
}}
QLabel#chip {{
    background: #134e4a;
    color: #99f6e4;
    border: 1px solid #2dd4bf;
    border-radius: 10px;
    padding: 4px 10px;
    font-weight: 700;
}}
QLabel#note {{
    color: {TEXT_MUTED};
    padding: 2px 2px 8px 2px;
}}
QFrame#headerBar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #0f766e, stop:0.45 #0e7490, stop:1 #1d4ed8);
    border-radius: 16px;
}}
QFrame#headerBar QLabel {{
    color: #f8fafc;
    background: transparent;
}}
QFrame#statusCard {{
    background: {MUTED};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#statusCard QLabel#cardTitle {{
    color: {TEXT_MUTED};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.6px;
}}
QFrame#statusCard QLabel#cardValue {{
    font-size: 16px;
    font-weight: 800;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px;
}}
QScrollBar::handle:vertical {{
    background: #334155;
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QMessageBox {{
    background: {CARD};
}}
QMessageBox QLabel {{
    color: {TEXT};
}}
QMessageBox QPushButton {{
    min-width: 88px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor("#0a1017"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(MUTED))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(MUTED))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(PRIMARY_DARK))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ecfeff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(CARD))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_MUTED))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
