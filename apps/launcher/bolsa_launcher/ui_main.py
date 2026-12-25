"""Ventana principal del lanzador: menús, barra de herramientas, pestañas y estado."""

from __future__ import annotations

import webbrowser
from pathlib import Path

from PySide6.QtCore import QObject, QSize, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QCloseEvent, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStatusBar,
    QStyle,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from bolsa_launcher.icons import launcher_icon
from bolsa_launcher.logs import read_registers
from bolsa_launcher.paths import AGENT_LOGS_DIR, DEV_LOGS_DIR, ICON_PNG, WEB_URL, bolsa_package_version
from bolsa_launcher.crashlog import write_crash
from bolsa_launcher.probes import ProbeSnapshot
from bolsa_launcher.supervisor import Supervisor
from bolsa_launcher.tasks_win import STACK_START_TASKS, disable_task, list_tasks
from bolsa_launcher.theme import DANGER, INFO, PRIMARY, SUCCESS, TEXT_MUTED, WARN
from bolsa_launcher.updater import run_update
from bolsa_launcher.users import list_users
from bolsa_launcher.version import (
    ASSISTANT_CREDIT,
    DEVELOPER_CREDIT,
    LAUNCHER_NAME,
    LAUNCHER_VERSION,
)


class JobWorker(QObject):
    finished = Signal(bool, str)
    _kick = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._fn = None
        self._kick.connect(self._execute, Qt.ConnectionType.QueuedConnection)

    def submit(self, fn) -> None:
        self._fn = fn
        self._kick.emit()

    def _execute(self) -> None:
        fn = self._fn
        self._fn = None
        if fn is None:
            self.finished.emit(False, "Trabajo vacío.")
            return
        try:
            ok, detail = fn()
        except Exception as error:  # noqa: BLE001 — el panel debe mostrar cualquier fallo operativo
            self.finished.emit(False, str(error))
            return
        self.finished.emit(bool(ok), str(detail))


class RefreshWorker(QObject):
    finished = Signal()
    requested = Signal(str)

    def __init__(self, supervisor: Supervisor) -> None:
        super().__init__()
        self._supervisor = supervisor
        self.payload: dict[str, object] = {"tab": "", "error": ""}
        self.requested.connect(self.run, Qt.ConnectionType.QueuedConnection)

    def run(self, tab_name: str) -> None:
        payload: dict[str, object] = {"tab": tab_name, "error": ""}
        try:
            payload["snap"] = self._supervisor.current_snapshot()
            if tab_name == "USUARIOS":
                rows, error = list_users()
                payload["users"] = [
                    {
                        "login": row.login,
                        "role": row.role,
                        "created_at": row.created_at,
                        "disabled_at": row.disabled_at,
                    }
                    for row in rows
                ]
                payload["users_error"] = error
            elif tab_name == "REGISTROS":
                payload["logs"] = read_registers()
            elif tab_name == "TAREAS":
                payload["tasks"] = [
                    {
                        "name": task.name,
                        "present": task.present,
                        "status": task.status,
                        "next_run": task.next_run,
                        "last_result": task.last_result,
                    }
                    for task in list_tasks()
                ]
        except Exception as error:  # noqa: BLE001 — un fallo de sonda no debe tumbar el panel
            payload["error"] = str(error)
        self.payload = payload
        self.finished.emit()


def _std_icon(widget: QWidget, pixmap: QStyle.StandardPixmap, color: str = "#f8fafc") -> QIcon:
    source = widget.style().standardIcon(pixmap).pixmap(18, 18)
    if source.isNull():
        return widget.style().standardIcon(pixmap)
    tinted = QPixmap(source.size())
    tinted.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tinted)
    painter.drawPixmap(0, 0, source)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QColor(color))
    painter.end()
    return QIcon(tinted)


class StatusCard(QFrame):
    def __init__(self, title: str, accent: str) -> None:
        super().__init__()
        self.setObjectName("statusCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(86)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        self._title = QLabel(title.upper())
        self._title.setObjectName("cardTitle")
        self._value = QLabel("—")
        self._value.setObjectName("cardValue")
        self._hint = QLabel("")
        self._hint.setObjectName("heroSubtitle")
        layout.addWidget(self._title)
        layout.addWidget(self._value)
        layout.addWidget(self._hint)
        self.set_state("—", TEXT_MUTED, "", accent)

    def set_state(self, value: str, color: str, hint: str, accent: str) -> None:
        self._value.setText(value)
        self._value.setStyleSheet(f"color: {color};")
        self._hint.setText(hint)
        self.setStyleSheet(
            "QFrame#statusCard {"
            f"background: #1a2230; border: 1px solid #243044; border-left: 5px solid {accent};"
            "border-radius: 14px;}"
        )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.supervisor = Supervisor()
        self._job_thread: QThread | None = None
        self._job_worker: JobWorker | None = None
        self._refresh_thread: QThread | None = None
        self._refresh_worker: RefreshWorker | None = None
        self._refreshing = False
        self._refresh_pending = False
        self._closing = False
        self._close_accepted = False
        self._close_waiting_job = False
        self._close_stopping = False
        self._close_retries = 0
        self._last_snap: ProbeSnapshot | None = None

        self.setWindowTitle(f"{LAUNCHER_NAME} {LAUNCHER_VERSION}")
        self.resize(1180, 780)
        icon = launcher_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_body()
        self._build_status()
        self._start_worker_threads()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_views)
        self._timer.start(4000)
        self.refresh_views()
        self.statusBar().showMessage(self.supervisor.last_message)

    def _build_actions(self) -> None:
        self.act_start_app = QAction("Iniciar APP", self)
        self.act_stop_app = QAction("Detener APP", self)
        self.act_restart_server = QAction("Reiniciar servidor", self)
        self.act_restart_app = QAction("Reiniciar APP", self)
        self.act_open_app = QAction("Abrir APP", self)
        self.act_update = QAction("Actualizar", self)
        self.act_start_db = QAction("Iniciar BD", self)
        self.act_stop_db = QAction("Detener BD", self)
        self.act_stop_all = QAction("Detener todo", self)
        self.act_quit = QAction("Salir", self)
        self.act_refresh = QAction("Actualizar vista", self)
        self.act_doctor = QAction("Diagnóstico", self)
        self.act_free_ports = QAction("Liberar puertos", self)
        self.act_startup = QAction("Informe de arranque", self)
        self.act_open_logs = QAction("Abrir carpeta de logs", self)
        self.act_tasks = QAction("Tareas de Windows", self)
        self.act_users = QAction("Lista de usuarios", self)
        self.act_about = QAction("Acerca de", self)

        self.act_start_app.triggered.connect(self.on_start_app)
        self.act_stop_app.triggered.connect(self.on_stop_app)
        self.act_restart_server.triggered.connect(self.on_restart_server)
        self.act_restart_app.triggered.connect(self.on_restart_app)
        self.act_open_app.triggered.connect(self.on_open_app)
        self.act_update.triggered.connect(self.on_update)
        self.act_start_db.triggered.connect(self.on_start_db)
        self.act_stop_db.triggered.connect(self.on_stop_db)
        self.act_stop_all.triggered.connect(self.on_stop_all)
        self.act_quit.triggered.connect(self.close)
        self.act_refresh.triggered.connect(self.refresh_views)
        self.act_doctor.triggered.connect(self.on_doctor)
        self.act_free_ports.triggered.connect(self.on_free_ports)
        self.act_startup.triggered.connect(self.on_startup_report)
        self.act_open_logs.triggered.connect(self.on_open_logs)
        self.act_tasks.triggered.connect(lambda: self.tabs.setCurrentWidget(self.tab_tasks))
        self.act_users.triggered.connect(lambda: self.tabs.setCurrentWidget(self.tab_users))
        self.act_about.triggered.connect(self.on_about)
        self._assign_action_icons()

    def _assign_action_icons(self) -> None:
        mapping = (
            (self.act_start_app, QStyle.StandardPixmap.SP_MediaPlay),
            (self.act_stop_app, QStyle.StandardPixmap.SP_MediaStop),
            (self.act_restart_server, QStyle.StandardPixmap.SP_BrowserReload),
            (self.act_restart_app, QStyle.StandardPixmap.SP_BrowserReload),
            (self.act_open_app, QStyle.StandardPixmap.SP_DialogOpenButton),
            (self.act_update, QStyle.StandardPixmap.SP_ArrowDown),
            (self.act_start_db, QStyle.StandardPixmap.SP_MediaPlay),
            (self.act_stop_db, QStyle.StandardPixmap.SP_MediaStop),
            (self.act_stop_all, QStyle.StandardPixmap.SP_MediaStop),
            (self.act_quit, QStyle.StandardPixmap.SP_DialogCloseButton),
            (self.act_refresh, QStyle.StandardPixmap.SP_BrowserReload),
            (self.act_doctor, QStyle.StandardPixmap.SP_MessageBoxInformation),
            (self.act_free_ports, QStyle.StandardPixmap.SP_DialogResetButton),
            (self.act_startup, QStyle.StandardPixmap.SP_FileDialogInfoView),
            (self.act_open_logs, QStyle.StandardPixmap.SP_DirOpenIcon),
            (self.act_tasks, QStyle.StandardPixmap.SP_FileDialogListView),
            (self.act_users, QStyle.StandardPixmap.SP_FileDialogContentsView),
            (self.act_about, QStyle.StandardPixmap.SP_MessageBoxQuestion),
        )
        for action, pixmap in mapping:
            action.setIcon(_std_icon(self, pixmap))

    def _build_menus(self) -> None:
        menu_file = self.menuBar().addMenu("Archivo")
        menu_file.addAction(self.act_start_app)
        menu_file.addAction(self.act_stop_app)
        menu_file.addAction(self.act_stop_all)
        menu_file.addSeparator()
        menu_file.addAction(self.act_quit)

        self.menu_view = self.menuBar().addMenu("Ver")
        self.act_show_toolbar = QAction("Barra de herramientas", self, checkable=True, checked=True)
        self.act_show_status = QAction("Barra de estado", self, checkable=True, checked=True)
        self.act_show_toolbar.toggled.connect(lambda on: self.toolbar.setVisible(on))
        self.act_show_status.toggled.connect(lambda on: self.statusBar().setVisible(on))
        self.menu_view.addAction(self.act_show_toolbar)
        self.menu_view.addAction(self.act_show_status)
        self.menu_view.addAction(self.act_refresh)

        menu_tools = self.menuBar().addMenu("Herramientas")
        menu_tools.addAction(self.act_doctor)
        menu_tools.addAction(self.act_free_ports)
        menu_tools.addAction(self.act_startup)
        menu_tools.addAction(self.act_open_logs)
        menu_tools.addAction(self.act_tasks)
        menu_tools.addAction(self.act_update)

        menu_users = self.menuBar().addMenu("Usuarios")
        menu_users.addAction(self.act_users)

        menu_help = self.menuBar().addMenu("Ayuda")
        menu_help.addAction(self.act_about)

    def _style_toolbar_button(self, action: QAction, object_name: str) -> None:
        self.toolbar.addAction(action)
        widget = self.toolbar.widgetForAction(action)
        if widget is not None:
            widget.setObjectName(object_name)
            widget.setCursor(Qt.CursorShape.PointingHandCursor)

    def _build_toolbar(self) -> None:
        self.toolbar = QToolBar("Herramientas")
        self.toolbar.setMovable(False)
        self.toolbar.setIconSize(QSize(18, 18))
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(self.toolbar)
        self._style_toolbar_button(self.act_start_app, "btnStart")
        self._style_toolbar_button(self.act_stop_app, "btnStop")
        self._style_toolbar_button(self.act_restart_server, "btnRestart")
        self._style_toolbar_button(self.act_restart_app, "btnRestart")
        self._style_toolbar_button(self.act_open_app, "btnOpen")
        self._style_toolbar_button(self.act_update, "btnUpdate")
        self.toolbar.addSeparator()
        self._style_toolbar_button(self.act_start_db, "btnDb")
        self._style_toolbar_button(self.act_stop_db, "btnStop")

    def _plain(self) -> QPlainTextEdit:
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setFont(QFont("Cascadia Mono", 10))
        return edit

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("headerBar")
        header.setMinimumHeight(78)
        row = QHBoxLayout(header)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(14)
        logo = QLabel()
        pixmap = QPixmap(str(ICON_PNG)) if ICON_PNG.exists() else QPixmap()
        if not pixmap.isNull():
            logo.setPixmap(
                pixmap.scaled(52, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("Bolsa V1")
        title.setObjectName("heroTitle")
        subtitle = QLabel("Lanzador de operaciones · APP, BD, diagnóstico y registros")
        subtitle.setObjectName("heroSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        chip = QLabel(f"v{LAUNCHER_VERSION}  ·  Bolsa {bolsa_package_version()}")
        chip.setObjectName("chip")
        row.addWidget(logo)
        row.addLayout(titles, 1)
        row.addWidget(chip, 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def _build_body(self) -> None:
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 12, 14, 10)
        layout.setSpacing(12)
        layout.addWidget(self._build_header())
        self._build_tabs()
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

    def _build_tabs(self) -> None:
        self.tabs = QTabWidget()

        self.tab_status = QWidget()
        status_layout = QVBoxLayout(self.tab_status)
        status_layout.setSpacing(12)
        cards = QGridLayout()
        cards.setHorizontalSpacing(10)
        cards.setVerticalSpacing(10)
        self.card_app = StatusCard("APP", PRIMARY)
        self.card_db = StatusCard("Base de datos", SUCCESS)
        self.card_api = StatusCard("API", INFO)
        self.card_web = StatusCard("Web", WARN)
        self.card_docker = StatusCard("Docker", PRIMARY)
        self.card_ollama = StatusCard("Ollama", "#a78bfa")
        for i, card in enumerate(
            (self.card_app, self.card_db, self.card_api, self.card_web, self.card_docker, self.card_ollama)
        ):
            cards.addWidget(card, i // 3, i % 3)
        self.status_text = self._plain()
        status_layout.addLayout(cards)
        status_layout.addWidget(self.status_text, 1)
        self.tabs.addTab(self.tab_status, "ESTADO")

        self.tab_users = QWidget()
        users_layout = QVBoxLayout(self.tab_users)
        self.users_note = QLabel("Lectura de la tabla users. Esta versión no crea ni borra usuarios.")
        self.users_note.setObjectName("note")
        self.users_table = QTableWidget(0, 4)
        self.users_table.setHorizontalHeaderLabels(["Login", "Rol", "Alta", "Estado"])
        self.users_table.horizontalHeader().setStretchLastSection(True)
        self.users_table.setAlternatingRowColors(True)
        self.users_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.users_table.setColumnWidth(0, 180)
        self.users_table.setColumnWidth(2, 220)
        users_layout.addWidget(self.users_note)
        users_layout.addWidget(self.users_table)
        self.tabs.addTab(self.tab_users, "USUARIOS")

        self.tab_diag = QWidget()
        diag_layout = QVBoxLayout(self.tab_diag)
        diag_buttons = QHBoxLayout()
        btn_doctor = QPushButton("Ejecutar diagnóstico")
        btn_health = QPushButton("Comprobar health")
        btn_doctor.setObjectName("btnPrimary")
        btn_health.setObjectName("btnInfo")
        btn_doctor.setIcon(_std_icon(self, QStyle.StandardPixmap.SP_MessageBoxInformation))
        btn_health.setIcon(_std_icon(self, QStyle.StandardPixmap.SP_DialogApplyButton))
        btn_doctor.clicked.connect(self.on_doctor)
        btn_health.clicked.connect(self.on_health)
        diag_buttons.addWidget(btn_doctor)
        diag_buttons.addWidget(btn_health)
        diag_buttons.addStretch()
        self.diag_text = self._plain()
        diag_layout.addLayout(diag_buttons)
        diag_layout.addWidget(self.diag_text)
        self.tabs.addTab(self.tab_diag, "DIAGNOSTICO")

        self.tab_logs = QWidget()
        logs_layout = QVBoxLayout(self.tab_logs)
        self.logs_text = self._plain()
        logs_layout.addWidget(self.logs_text)
        self.tabs.addTab(self.tab_logs, "REGISTROS")

        self.tab_db = QWidget()
        db_layout = QVBoxLayout(self.tab_db)
        db_buttons = QHBoxLayout()
        btn_dump = QPushButton("Crear copia")
        btn_list = QPushButton("Listar copias")
        btn_dump.setObjectName("btnPrimary")
        btn_list.setObjectName("btnInfo")
        btn_dump.setIcon(_std_icon(self, QStyle.StandardPixmap.SP_DialogSaveButton))
        btn_list.setIcon(_std_icon(self, QStyle.StandardPixmap.SP_FileDialogListView))
        btn_dump.clicked.connect(self.on_dump)
        btn_list.clicked.connect(self.on_list_backups)
        db_buttons.addWidget(btn_dump)
        db_buttons.addWidget(btn_list)
        db_buttons.addStretch()
        self.db_text = self._plain()
        db_layout.addLayout(db_buttons)
        db_layout.addWidget(self.db_text)
        self.tabs.addTab(self.tab_db, "BD")

        self.tab_tasks = QWidget()
        tasks_layout = QVBoxLayout(self.tab_tasks)
        task_buttons = QHBoxLayout()
        btn_disable_stack = QPushButton("Deshabilitar tareas StackReady")
        btn_disable_stack.setObjectName("btnWarn")
        btn_disable_stack.setIcon(_std_icon(self, QStyle.StandardPixmap.SP_DialogCancelButton))
        btn_disable_stack.clicked.connect(self.on_disable_stack_tasks)
        task_buttons.addWidget(btn_disable_stack)
        task_buttons.addStretch()
        self.tasks_table = QTableWidget(0, 5)
        self.tasks_table.setHorizontalHeaderLabels(
            ["Tarea", "Registrada", "Estado", "Próxima", "Último resultado"]
        )
        self.tasks_table.horizontalHeader().setStretchLastSection(True)
        self.tasks_table.setAlternatingRowColors(True)
        self.tasks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tasks_table.setColumnWidth(0, 220)
        self.tasks_table.setColumnWidth(1, 90)
        self.tasks_table.setColumnWidth(2, 120)
        self.tasks_table.setColumnWidth(3, 180)
        tasks_layout.addLayout(task_buttons)
        tasks_layout.addWidget(self.tasks_table)
        self.tabs.addTab(self.tab_tasks, "TAREAS")

        self.tabs.currentChanged.connect(lambda _i: self.refresh_views())

    def _build_status(self) -> None:
        bar = QStatusBar()
        self.setStatusBar(bar)
        self.lbl_app = QLabel("APP: —")
        self.lbl_db = QLabel("BD: —")
        self.lbl_api = QLabel("API: —")
        self.lbl_web = QLabel("Web: —")
        self.lbl_tick = QLabel("")
        for widget in (self.lbl_app, self.lbl_db, self.lbl_api, self.lbl_web, self.lbl_tick):
            bar.addPermanentWidget(widget)

    def _paint_pill(self, label: QLabel, text: str, ok: bool, warn: bool = False) -> None:
        label.setText(text)
        if ok:
            label.setStyleSheet("background:#134e4a; color:#99f6e4; border-radius:8px; padding:3px 8px; font-weight:700;")
        elif warn:
            label.setStyleSheet("background:#78350f; color:#fde68a; border-radius:8px; padding:3px 8px; font-weight:700;")
        else:
            label.setStyleSheet("background:#3f1d1d; color:#fecaca; border-radius:8px; padding:3px 8px; font-weight:700;")

    def _set_busy(self, busy: bool) -> None:
        if busy:
            self.supervisor.begin_exclusive()
        else:
            self.supervisor.end_exclusive()
        for action in (
            self.act_start_app,
            self.act_stop_app,
            self.act_restart_server,
            self.act_restart_app,
            self.act_update,
            self.act_start_db,
            self.act_stop_db,
            self.act_stop_all,
        ):
            action.setEnabled(not busy)

    def _start_worker_threads(self) -> None:
        self._job_thread = QThread(self)
        self._job_worker = JobWorker()
        self._job_worker.moveToThread(self._job_thread)
        self._job_worker.finished.connect(self._job_finished)
        self._job_thread.finished.connect(self._job_worker.deleteLater)
        self._job_thread.start()

        self._refresh_thread = QThread(self)
        self._refresh_worker = RefreshWorker(self.supervisor)
        self._refresh_worker.moveToThread(self._refresh_thread)
        self._refresh_worker.finished.connect(self._refresh_finished)
        self._refresh_thread.finished.connect(self._refresh_worker.deleteLater)
        self._refresh_thread.start()

    def _threads_running(self) -> bool:
        for thread in (self._job_thread, self._refresh_thread):
            if thread is not None and thread.isRunning():
                return True
        return False

    def _request_thread_stop(self) -> None:
        for thread in (self._job_thread, self._refresh_thread):
            if thread is None:
                continue
            thread.quit()

    def _run_job(self, title: str, fn) -> None:
        if self._closing:
            return
        if self.supervisor.busy or self.supervisor.exclusive:
            QMessageBox.information(self, title, "Hay una operación en curso.")
            return
        if self._job_worker is None:
            QMessageBox.warning(self, title, "El hilo de trabajo no está disponible.")
            return
        self._set_busy(True)
        self.statusBar().showMessage(f"{title}…")
        self._job_worker.submit(fn)

    def _submit_internal_job(self, fn) -> bool:
        if self._job_worker is None:
            return False
        self._set_busy(True)
        self._job_worker.submit(fn)
        return True

    def _job_finished(self, ok: bool, detail: str) -> None:
        self._set_busy(False)
        if self._close_waiting_job:
            if self._refreshing:
                return
            self._close_waiting_job = False
            self._begin_close_stop()
            return
        if self._close_stopping:
            self._close_stopping = False
            if not ok:
                QMessageBox.warning(
                    self,
                    "Cerrar lanzador",
                    detail or "No se pudo detener la APP de forma segura. La BD se deja en marcha.",
                )
                self._closing = False
                self.supervisor.hold_mutations(False)
                self._timer.start(4000)
                self.statusBar().showMessage(
                    "Cierre cancelado: la APP propia sigue bajo control. La BD se deja en marcha."
                )
                return
            self._shutdown_threads_then_close()
            return
        self.statusBar().showMessage(self.supervisor.last_message if ok else "Operación con error")
        target = self.diag_text if self.tabs.currentWidget() == self.tab_diag else self.db_text
        if self.tabs.currentWidget() == self.tab_db:
            target = self.db_text
        elif self.tabs.currentWidget() == self.tab_diag:
            target = self.diag_text
        else:
            target = self.status_text
        if detail:
            target.appendPlainText(detail)
        if not ok:
            QMessageBox.warning(self, "Lanzador", detail or "La operación no se completó.")
        self.refresh_views()

    def refresh_views(self) -> None:
        if self._closing:
            return
        if self._refreshing:
            self._refresh_pending = True
            return
        if self._refresh_worker is None:
            self._refreshing = False
            return
        self._refreshing = True
        self._refresh_pending = False
        tab = self.tabs.tabText(self.tabs.currentIndex())
        self._refresh_worker.requested.emit(tab)

    def _refresh_finished(self) -> None:
        worker = self._refresh_worker
        payload = dict(worker.payload) if worker is not None else {}
        try:
            self._refreshing = False
            if self._closing:
                if self._close_waiting_job and not (self.supervisor.busy or self.supervisor.exclusive):
                    self._close_waiting_job = False
                    self._begin_close_stop()
                return
            if not isinstance(payload, dict):
                payload = {}
            error = str(payload.get("error") or "")
            snap = payload.get("snap")
            if isinstance(snap, ProbeSnapshot):
                self._last_snap = snap
                self._paint_status(snap)
                current = self.tabs.currentWidget()
                if current == self.tab_status:
                    self.status_text.setPlainText(self._status_report(snap))
                elif current == self.tab_db:
                    self.db_text.setPlainText(self._db_report(snap))
            if error:
                self.statusBar().showMessage(f"Sonda: {error}")
            else:
                tab = str(payload.get("tab") or "")
                if tab == "USUARIOS":
                    users_payload = payload.get("users")
                    if isinstance(users_payload, list):
                        self._paint_users(users_payload, str(payload.get("users_error") or ""))
                elif tab == "REGISTROS":
                    self.logs_text.setPlainText(str(payload.get("logs") or ""))
                elif tab == "TAREAS":
                    tasks = payload.get("tasks")
                    if isinstance(tasks, list):
                        self._paint_tasks(tasks)
            current_tab = self.tabs.tabText(self.tabs.currentIndex())
            finished_tab = str(payload.get("tab") or "")
            if self._refresh_pending or current_tab != finished_tab:
                QTimer.singleShot(0, self.refresh_views)
        except Exception as error:  # noqa: BLE001 — un fallo de pintado no debe congelar el panel
            self._refreshing = False
            self.statusBar().showMessage(f"Vista: {error}")

    def _status_color(self, ok: bool, pending: bool = False) -> str:
        if ok:
            return SUCCESS
        if pending:
            return WARN
        return DANGER

    def _paint_status(self, snap: ProbeSnapshot) -> None:
        workers_ok = snap.scheduler_alive and snap.queue_alive
        if snap.api_ready and snap.web_up and workers_ok:
            app = "lista"
            app_pending = False
        elif self.supervisor.owned_app_running or snap.api_port_busy:
            app = "arrancando"
            app_pending = True
        else:
            app = "parada"
            app_pending = False
        app_ok = app == "lista"
        owned = "propia" if self.supervisor.owned_app_running else "no propia"
        self.card_app.set_state(
            app.upper(),
            self._status_color(app_ok, app_pending),
            f"Disponibilidad básica · {owned}",
            PRIMARY,
        )
        self.card_db.set_state(
            "LISTA" if snap.postgres_ready else "PARADA",
            self._status_color(snap.postgres_ready),
            "PostgreSQL :5432",
            SUCCESS,
        )
        self.card_api.set_state(
            "ARRIBA" if snap.api_up else "ABAJO",
            self._status_color(snap.api_up, snap.api_port_busy and not snap.api_up),
            f":8000 · ready {'OK' if snap.api_ready else 'no'}",
            INFO,
        )
        self.card_web.set_state(
            "ARRIBA" if snap.web_up else "ABAJO",
            self._status_color(snap.web_up, snap.web_port_busy and not snap.web_up),
            "Vite :5173",
            WARN,
        )
        self.card_docker.set_state(
            "EN MARCHA" if snap.docker_daemon else "PARADO",
            self._status_color(snap.docker_daemon),
            "AutoStart " + ("sí" if snap.docker_autostart else "no" if snap.docker_autostart is False else "?"),
            PRIMARY,
        )
        self.card_ollama.set_state(
            "ARRIBA" if snap.ollama_up else "PARADO",
            self._status_color(snap.ollama_up),
            ":11434",
            "#a78bfa",
        )

        self._paint_pill(self.lbl_app, f"APP: {app}", app_ok, app_pending)
        self._paint_pill(self.lbl_db, "BD: lista" if snap.postgres_ready else "BD: parada", snap.postgres_ready)
        self._paint_pill(self.lbl_api, "API: arriba" if snap.api_up else "API: abajo", snap.api_up)
        self._paint_pill(self.lbl_web, "Web: arriba" if snap.web_up else "Web: abajo", snap.web_up)
        from datetime import datetime

        self.lbl_tick.setText(datetime.now().strftime("%H:%M:%S"))
        self.lbl_tick.setStyleSheet("color:#8b98a8; font-weight:600; padding:3px 8px;")

    def _status_report(self, snap: ProbeSnapshot) -> str:
        autostart = (
            "sí" if snap.docker_autostart else "no" if snap.docker_autostart is False else "desconocido"
        )
        lines = [
            f"Lanzador {LAUNCHER_VERSION} · Bolsa {bolsa_package_version()}",
            f"Docker CLI: {'sí' if snap.docker_cli else 'no'}",
            f"Docker daemon: {'en marcha' if snap.docker_daemon else 'parado'}",
            f"Docker AutoStart: {autostart}",
            f"PostgreSQL: {'listo' if snap.postgres_ready else 'parado'}",
            f"Alembic: {snap.alembic or '—'} · head: {snap.alembic_head or '—'}",
            f"Ollama :11434: {'arriba' if snap.ollama_up else 'parado'}",
            f"API :8000 HTTP responde: {'sí' if snap.api_up else 'no'} · ready: {'sí' if snap.api_ready else 'no'}",
            f"Web :5173 HTTP responde: {'sí' if snap.web_up else 'no'}",
            "Comando Iniciar APP: node scripts/run-dev.mjs",
            (
                f"Scheduler PID {snap.scheduler_pid or '—'} vivo: "
                f"{'sí' if snap.scheduler_pid_alive else 'no'} · heartbeat reciente: "
                f"{'sí' if snap.scheduler_heartbeat_fresh else 'no'}"
            ),
            (
                f"Cola PID {snap.queue_pid or '—'} vivo: "
                f"{'sí' if snap.queue_pid_alive else 'no'} · heartbeat reciente: "
                f"{'sí' if snap.queue_heartbeat_fresh else 'no'}"
            ),
            "APP lista = disponibilidad básica (API ready + Web + heartbeats). No acredita identidad de instancia ni DÍA-D.",
            f"AUTO SIM: {'ON' if snap.auto_sim_enabled else 'OFF'}",
            f"PAPER: {'ON' if snap.paper_enabled else 'OFF'}",
            (
                f"DÍA-D worker-status: {'canProcess' if snap.dia_d_can_process else 'no procesa'}"
                f" ({snap.dia_d_reason or 'sin motivo'})"
            ),
            f"activationAllowed: {str(snap.activation_allowed).lower()}",
            f"XTB :3002: {'ocupado' if snap.xtb_up else 'libre'}",
            f"Health: {snap.health_status}",
            f"Último estado dev.json: {snap.last_stop_reason or '—'}",
            f"Proceso propio del lanzador: {'sí' if self.supervisor.owned_app_running else 'no'}",
            "",
            "Componentes /api/health:",
        ]
        if snap.components:
            for name, status in sorted(snap.components.items()):
                lines.append(f"  {name}: {status}")
        else:
            lines.append("  (API no disponible)")
        lines.append("")
        lines.append(self.supervisor.last_message)
        return "\n".join(lines)

    def _db_report(self, snap: ProbeSnapshot) -> str:
        return "\n".join(
            [
                f"PostgreSQL: {'listo' if snap.postgres_ready else 'parado'}",
                f"Alembic: {snap.alembic or '—'}",
                f"Ollama: {'arriba' if snap.ollama_up else 'parado'}",
                "Restaurar copias no está en esta versión (sigue siendo CLI: pnpm db:restore).",
                "Pulsa «Listar copias» o «Crear copia».",
            ]
        )

    def _paint_users(self, rows: object, error: str) -> None:
        self.users_table.setRowCount(0)
        if error:
            self.users_note.setText(error)
            return
        if not isinstance(rows, list):
            return
        self.users_note.setText(f"{len(rows)} usuario(s). Solo lectura; no se muestran contraseñas.")
        self.users_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            if isinstance(row, dict):
                values = [
                    str(row.get("login") or ""),
                    str(row.get("role") or ""),
                    str(row.get("created_at") or ""),
                    str(row.get("disabled_at") or ""),
                ]
            else:
                values = [row.login, row.role, row.created_at, row.disabled_at]
            for j, value in enumerate(values):
                self.users_table.setItem(i, j, QTableWidgetItem(value))

    def _paint_tasks(self, tasks: list) -> None:
        self.tasks_table.setRowCount(len(tasks))
        for i, task in enumerate(tasks):
            if isinstance(task, dict):
                values = [
                    str(task.get("name") or ""),
                    "sí" if task.get("present") else "no",
                    str(task.get("status") or ""),
                    str(task.get("next_run") or ""),
                    str(task.get("last_result") or ""),
                ]
            else:
                values = [
                    task.name,
                    "sí" if task.present else "no",
                    task.status,
                    task.next_run,
                    task.last_result,
                ]
            for j, value in enumerate(values):
                self.tasks_table.setItem(i, j, QTableWidgetItem(value))

    def _migration_notice(self) -> str:
        snap = self._last_snap
        current = snap.alembic if snap is not None else ""
        head = snap.alembic_head if snap is not None else ""
        lines = [
            "Iniciar APP ejecuta scripts/run-dev.mjs, que puede aplicar migraciones "
            "y cargar el catálogo. No es una operación solo de lectura.",
        ]
        if current and head and current != head:
            lines.append(f"Alembic actual: {current}. Head del repo: {head}.")
        lines.append(
            "Algunas migraciones no se revierten con downgrade "
            "(p. ej. 083 deduplica el diario de feedback)."
        )
        return "\n".join(lines)

    def on_start_app(self) -> None:
        answer = QMessageBox.question(
            self,
            "Iniciar APP",
            self._migration_notice() + "\n\n¿Continuar?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        def job():
            ok, detail = self.supervisor.start_app()
            if not ok:
                return False, detail
            ready_ok, ready_detail = self.supervisor.wait_until_ready()
            return ready_ok, f"{detail}\n{ready_detail}"

        self._run_job("Iniciar APP", job)

    def on_stop_app(self) -> None:
        self._run_job("Detener APP", self.supervisor.stop_app)

    def on_restart_server(self) -> None:
        self._run_job("Reiniciar servidor", self.supervisor.restart_server)

    def on_restart_app(self) -> None:
        self._run_job("Reiniciar APP", self.supervisor.restart_app)

    def on_open_app(self) -> None:
        webbrowser.open(WEB_URL)
        self.statusBar().showMessage(f"Abierta {WEB_URL}")

    def on_start_db(self) -> None:
        self._run_job("Iniciar BD", self.supervisor.start_db)

    def on_stop_db(self) -> None:
        self._run_job("Detener BD", lambda: self.supervisor.stop_db(include_ollama=False))

    def on_stop_all(self) -> None:
        self._run_job("Detener todo", self.supervisor.stop_all)

    def on_update(self) -> None:
        answer = QMessageBox.question(
            self,
            "Actualizar",
            "Actualizador de desarrollo: git pull --ff-only si el árbol está limpio, "
            "sin fijar tag ni rollback.\n"
            "Si hay APP propia se detendrá antes de instalar o migrar. "
            "Si hay un stack ajeno, se aborta.\n"
            + self._migration_notice()
            + "\n\n¿Continuar?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run_job("Actualizar", lambda: run_update(self.supervisor))

    def on_doctor(self) -> None:
        self.tabs.setCurrentWidget(self.tab_diag)
        self._run_job("Diagnóstico", self.supervisor.doctor)

    def on_health(self) -> None:
        self.tabs.setCurrentWidget(self.tab_diag)
        self._run_job("Health", self.supervisor.health)

    def on_free_ports(self) -> None:
        self._run_job("Liberar puertos", self.supervisor.free_ports)

    def on_startup_report(self) -> None:
        self.tabs.setCurrentWidget(self.tab_diag)
        self._run_job("Informe de arranque", self.supervisor.startup_report)

    def on_open_logs(self) -> None:
        folder = DEV_LOGS_DIR if DEV_LOGS_DIR.exists() else AGENT_LOGS_DIR
        Path(folder).mkdir(parents=True, exist_ok=True)
        webbrowser.open(folder.as_uri())

    def on_dump(self) -> None:
        snap = self.supervisor.current_snapshot()
        if not snap.postgres_ready:
            answer = QMessageBox.question(
                self,
                "Crear copia",
                "PostgreSQL está parado. ¿Iniciar la BD y crear la copia?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

            def job():
                ok, detail = self.supervisor.start_db()
                if not ok:
                    return False, detail
                dump_ok, dump_detail = self.supervisor.dump_db(require_ready=True)
                return dump_ok, f"{detail}\n{dump_detail}"

            self._run_job("Crear copia", job)
            return
        self._run_job("Crear copia", lambda: self.supervisor.dump_db(require_ready=True))

    def on_list_backups(self) -> None:
        self.tabs.setCurrentWidget(self.tab_db)
        self._run_job("Listar copias", self.supervisor.list_backups)

    def on_disable_stack_tasks(self) -> None:
        lines = []
        ok_all = True
        for name in STACK_START_TASKS:
            ok, detail = disable_task(name)
            ok_all = ok_all and ok
            lines.append(detail)
        self.refresh_views()
        if ok_all:
            QMessageBox.information(self, "Tareas", "\n".join(lines))
        else:
            QMessageBox.warning(self, "Tareas", "\n".join(lines))

    def on_about(self) -> None:
        QMessageBox.about(
            self,
            "Acerca de",
            (
                f"<b>{LAUNCHER_NAME}</b><br>"
                f"Versión del lanzador: {LAUNCHER_VERSION}<br>"
                f"Versión de Bolsa: {bolsa_package_version()}<br><br>"
                f"Desarrollador: {DEVELOPER_CREDIT}<br>"
                f"Asistencia: {ASSISTANT_CREDIT}"
            ),
        )

    def _begin_close_stop(self) -> None:
        self.statusBar().showMessage("Cerrando: se detiene la APP propia en el hilo de trabajo…")
        self._close_stopping = True
        if not self._submit_internal_job(self.supervisor.stop_all):
            self._close_stopping = False
            QMessageBox.warning(self, "Cerrar lanzador", "El hilo de trabajo no está disponible.")
            self._closing = False
            self.supervisor.hold_mutations(False)
            self._timer.start(4000)

    def _shutdown_threads_then_close(self) -> None:
        state = self.supervisor.supervised_state()
        write_crash(
            "launcher close "
            f"job_running={bool(self._job_thread and self._job_thread.isRunning())} "
            f"refresh_running={bool(self._refresh_thread and self._refresh_thread.isRunning())} "
            f"owned_pid={state.get('owned_pid')} session={state.get('session_id')}"
        )
        self._request_thread_stop()
        self._close_retries = 0
        self._poll_threads_then_close()

    def _poll_threads_then_close(self) -> None:
        if self._threads_running():
            self._close_retries += 1
            if self._close_retries > 40:
                self.statusBar().showMessage(
                    "El cierre espera a que terminen los hilos. La ventana no se destruye todavía."
                )
            QTimer.singleShot(250, self._poll_threads_then_close)
            return
        self._job_worker = None
        self._refresh_worker = None
        self._close_accepted = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._close_accepted:
            event.accept()
            return
        event.ignore()
        if self._closing:
            return
        self._closing = True
        self._timer.stop()
        self.supervisor.hold_mutations(True)
        self.statusBar().showMessage("Cerrando: se espera a la operación en curso…")
        if self.supervisor.busy or self.supervisor.exclusive or self._refreshing:
            self._close_waiting_job = True
            return
        self._begin_close_stop()
