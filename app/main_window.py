import math
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QGridLayout, QLabel, QPushButton, QToolBar,
    QDialog, QFormLayout, QLineEdit, QDialogButtonBox,
    QScrollArea, QStatusBar, QMessageBox, QSizePolicy,
)
from PyQt5.QtCore import Qt, pyqtSlot, QTimer
from PyQt5.QtGui import QFont, QColor, QPalette

from app.camera_thread import CameraThread
from app.camera_widget import CameraWidget
from app.alert_panel import AlertPanel


DARK_THEME = """
QMainWindow, QWidget   { background:#0f0f23; color:#ecf0f1; }
QScrollArea            { background:#0f0f23; border:none; }
QStatusBar             { background:#1a1a2e; color:#95a5a6; border-top:1px solid #2c3e50; }
QToolBar               { background:#1a1a2e; border-bottom:1px solid #2c3e50; spacing:6px; padding:4px; }
QLabel                 { color:#ecf0f1; }
QLineEdit              {
    background:#1e2d3d; color:#ecf0f1; border:1px solid #2c3e50;
    border-radius:4px; padding:4px;
}
QDialogButtonBox QPushButton {
    background:#2c3e50; color:white; border:none;
    padding:6px 14px; border-radius:4px;
}
QDialogButtonBox QPushButton:hover { background:#3d5166; }
"""

BTN_STYLE = (
    "QPushButton { background:#2c3e50; color:white; border:none; "
    "padding:6px 14px; border-radius:4px; font-size:12px; }"
    "QPushButton:hover { background:#3d5166; }"
)
BTN_DANGER = (
    "QPushButton { background:#c0392b; color:white; border:none; "
    "padding:6px 14px; border-radius:4px; font-size:12px; }"
    "QPushButton:hover { background:#e74c3c; }"
)


# ---------------------------------------------------------------------------
# Diálogo para agregar / editar una cámara
# ---------------------------------------------------------------------------

class CameraDialog(QDialog):
    def __init__(self, cam_number: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Configurar Cámara {cam_number}")
        self.setModal(True)
        self.setMinimumWidth(420)
        self.setStyleSheet(DARK_THEME)

        form = QFormLayout(self)
        form.setSpacing(10)
        form.setContentsMargins(16, 16, 16, 16)

        self._name = QLineEdit(f"Habitación {cam_number}")
        self._src  = QLineEdit("0")

        hint = QLabel(
            "Fuente: 0/1/2… → webcam local   |   rtsp://…  →  cámara IP/RTSP"
        )
        hint.setStyleSheet("color:#7f8c8d; font-size:10px;")
        hint.setWordWrap(True)

        form.addRow("Nombre:", self._name)
        form.addRow("Fuente:", self._src)
        form.addRow("", hint)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)

    def data(self) -> tuple[str, int | str]:
        src = self._src.text().strip()
        try:
            src = int(src)
        except ValueError:
            pass
        return self._name.text().strip() or f"Cámara", src


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self._threads: dict[int, CameraThread] = {}
        self._widgets: dict[int, CameraWidget] = {}
        self._cam_serial = 0          # contador global de cámaras creadas

        self._setup_ui()
        self._setup_toolbar()
        self.setStyleSheet(DARK_THEME)
        self.setWindowTitle("🏥  Sistema de Vigilancia — Adultos Mayores")
        self.setMinimumSize(1200, 720)

        # Actualizar reloj en status bar
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._update_clock)
        self._clock.start(1000)

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main = QHBoxLayout(central)
        main.setSpacing(8)
        main.setContentsMargins(8, 8, 8, 8)

        # ---- Área de cámaras (desplazable) ----
        self._cam_scroll = QScrollArea()
        self._cam_scroll.setWidgetResizable(True)
        self._cam_scroll.setStyleSheet("background:#0f0f23; border:none;")

        self._grid_container = QWidget()
        self._grid_container.setStyleSheet("background:#0f0f23;")
        self._grid = QGridLayout(self._grid_container)
        self._grid.setSpacing(8)

        self._placeholder = QLabel(
            "Presiona  ➕ Agregar Cámara  para iniciar el monitoreo"
        )
        self._placeholder.setAlignment(Qt.AlignCenter)
        self._placeholder.setStyleSheet(
            "color:#4a4a7a; font-size:18px; padding:40px;"
        )
        self._grid.addWidget(self._placeholder, 0, 0)
        self._cam_scroll.setWidget(self._grid_container)

        # ---- Panel de alertas ----
        self._alert_panel = AlertPanel()

        main.addWidget(self._cam_scroll, stretch=3)
        main.addWidget(self._alert_panel, stretch=1)

        # ---- Barra de estado ----
        self._statusbar = QStatusBar()
        self.setStatusBar(self._statusbar)

        self._cam_lbl = QLabel("Cámaras activas: 0")
        self._cam_lbl.setStyleSheet("color:#27ae60; padding:0 10px;")
        self._clock_lbl = QLabel()
        self._clock_lbl.setStyleSheet("color:#7f8c8d; padding:0 10px;")

        self._statusbar.addPermanentWidget(self._cam_lbl)
        self._statusbar.addPermanentWidget(self._clock_lbl)

    def _setup_toolbar(self):
        tb = QToolBar()
        tb.setMovable(False)
        self.addToolBar(tb)

        title = QLabel("  🏥  Monitor de Pacientes  ")
        title.setStyleSheet(
            "color:white; font-size:15px; font-weight:bold; padding:0 12px;"
        )
        tb.addWidget(title)
        tb.addSeparator()

        for label, slot, style in [
            ("➕  Agregar Cámara",    self._add_camera,    BTN_STYLE),
            ("➖  Quitar Última",     self._remove_last,   BTN_STYLE),
            ("⏹  Detener Todo",      self._stop_all,      BTN_DANGER),
        ]:
            btn = QPushButton(label)
            btn.setStyleSheet(style)
            btn.clicked.connect(slot)
            tb.addWidget(btn)

    # ------------------------------------------------------------------
    # Gestión de cámaras
    # ------------------------------------------------------------------

    def _rebuild_grid(self):
        """Re-coloca todos los widgets de cámara en la cuadrícula."""
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().setParent(None)

        n = len(self._widgets)
        if n == 0:
            self._grid.addWidget(self._placeholder, 0, 0)
            self._placeholder.show()
            return

        self._placeholder.hide()
        cols = max(1, math.ceil(math.sqrt(n)))

        for idx, widget in enumerate(self._widgets.values()):
            self._grid.addWidget(widget, idx // cols, idx % cols)
            widget.show()

        self._cam_lbl.setText(f"Cámaras activas: {n}")

    def _add_camera(self):
        self._cam_serial += 1
        dialog = CameraDialog(self._cam_serial, self)
        if dialog.exec_() != QDialog.Accepted:
            self._cam_serial -= 1
            return

        name, source = dialog.data()
        cam_id = self._cam_serial

        widget = CameraWidget(cam_id, name, self._grid_container)
        self._widgets[cam_id] = widget

        thread = CameraThread(cam_id, source, name, self)
        thread.frame_ready.connect(widget.update_frame)
        thread.alert_ready.connect(self._alert_panel.add_alert)
        thread.connection_changed.connect(widget.on_connection_changed)
        thread.start()
        self._threads[cam_id] = thread

        self._rebuild_grid()

    def _remove_last(self):
        if not self._threads:
            return
        cam_id = max(self._threads)
        self._stop_camera(cam_id)
        self._rebuild_grid()

    def _stop_camera(self, cam_id: int):
        if cam_id in self._threads:
            self._threads.pop(cam_id).stop()
        if cam_id in self._widgets:
            self._widgets.pop(cam_id).deleteLater()

    def _stop_all(self):
        for cam_id in list(self._threads):
            self._stop_camera(cam_id)
        self._rebuild_grid()

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    @pyqtSlot()
    def _update_clock(self):
        from datetime import datetime
        self._clock_lbl.setText(datetime.now().strftime("%d/%m/%Y  %H:%M:%S"))

    def closeEvent(self, event):
        self._stop_all()
        event.accept()
