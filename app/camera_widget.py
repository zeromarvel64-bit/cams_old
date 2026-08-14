import cv2
import numpy as np
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QLabel
from PyQt5.QtCore import Qt, pyqtSlot
from PyQt5.QtGui import QImage, QPixmap

from app.models import PatientState

# Colores por estado (hex CSS para QSS)
STATE_STYLE: dict[PatientState, tuple[str, str]] = {
    PatientState.STANDING:  ("#27ae60", "white"),
    PatientState.SITTING:   ("#2980b9", "white"),
    PatientState.LYING:     ("#8e44ad", "white"),
    PatientState.RESTLESS:  ("#f39c12", "white"),
    PatientState.FALLEN:    ("#e74c3c", "white"),
    PatientState.BED_EXIT:  ("#e67e22", "white"),
    PatientState.NO_DETECT: ("#5d6d7e", "#bdc3c7"),
    PatientState.UNKNOWN:   ("#5d6d7e", "#bdc3c7"),
}


class CameraWidget(QWidget):
    """Widget que muestra el feed de una cámara y su estado de paciente."""

    def __init__(self, camera_id: int, camera_name: str, parent=None):
        super().__init__(parent)
        self.camera_id   = camera_id
        self.camera_name = camera_name
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)

        # Barra de título
        self.title_lbl = QLabel(self.camera_name)
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setStyleSheet(
            "background:#2c3e50; color:white; font-weight:bold;"
            "padding:4px; border-radius:4px 4px 0 0; font-size:12px;"
        )

        # Frame de video
        self.video_lbl = QLabel()
        self.video_lbl.setAlignment(Qt.AlignCenter)
        self.video_lbl.setMinimumSize(280, 210)
        self.video_lbl.setSizePolicy(
            self.video_lbl.sizePolicy().horizontalPolicy(),
            self.video_lbl.sizePolicy().verticalPolicy(),
        )
        self.video_lbl.setStyleSheet("background:#111122;")

        # Barra de estado
        self.status_lbl = QLabel("Iniciando…")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setStyleSheet(
            "background:#5d6d7e; color:#bdc3c7; font-weight:bold;"
            "padding:4px; border-radius:0 0 4px 4px; font-size:11px;"
        )

        layout.addWidget(self.title_lbl)
        layout.addWidget(self.video_lbl, stretch=1)
        layout.addWidget(self.status_lbl)

        self._set_border("normal")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_border(self, mode: str):
        if mode == "alert":
            self.setStyleSheet(
                "CameraWidget { border:3px solid #e74c3c; border-radius:6px; "
                "background:#1a0a0a; }"
            )
        elif mode == "warn":
            self.setStyleSheet(
                "CameraWidget { border:3px solid #e67e22; border-radius:6px; "
                "background:#1a1000; }"
            )
        else:
            self.setStyleSheet(
                "CameraWidget { border:2px solid #2c3e50; border-radius:6px; "
                "background:#0f0f23; }"
            )

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    @pyqtSlot(int, object, object)
    def update_frame(self, camera_id: int, frame: np.ndarray, status):
        if camera_id != self.camera_id:
            return

        # Convertir BGR → RGB → QPixmap
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg).scaled(
            self.video_lbl.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.video_lbl.setPixmap(pixmap)

        if status is None:
            return

        state = status.state
        bg, fg = STATE_STYLE.get(state, ("#5d6d7e", "#bdc3c7"))
        self.status_lbl.setText(state.value)
        self.status_lbl.setStyleSheet(
            f"background:{bg}; color:{fg}; font-weight:bold;"
            "padding:4px; border-radius:0 0 4px 4px; font-size:11px;"
        )

        if state == PatientState.FALLEN:
            self._set_border("alert")
        elif state in (PatientState.BED_EXIT, PatientState.RESTLESS):
            self._set_border("warn")
        else:
            self._set_border("normal")

    @pyqtSlot(int, str)
    def on_connection_changed(self, camera_id: int, msg: str):
        if camera_id == self.camera_id:
            self.title_lbl.setText(f"{self.camera_name}  [{msg}]")
