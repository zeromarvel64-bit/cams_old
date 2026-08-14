import cv2
import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal

from app.detection import PatientDetector
from app.models import Alert, AlertType, PatientState


class CameraThread(QThread):
    """Hilo independiente para capturar y analizar una cámara."""

    # (camera_id, frame_ndarray, PatientStatus | None)
    frame_ready = pyqtSignal(int, object, object)
    # Alert
    alert_ready = pyqtSignal(object)
    # (camera_id, mensaje_str)
    connection_changed = pyqtSignal(int, str)

    def __init__(self, camera_id: int, source, camera_name: str, parent=None):
        super().__init__(parent)
        self.camera_id   = camera_id
        self.source      = source        # int (índice webcam) o str (URL RTSP/archivo)
        self.camera_name = camera_name
        self._running    = False
        self.detector    = PatientDetector(process_every_n=2)

    # ------------------------------------------------------------------
    # Hilo principal
    # ------------------------------------------------------------------

    def run(self):
        self._running = True
        cap = cv2.VideoCapture(self.source)

        if not cap.isOpened():
            self.connection_changed.emit(self.camera_id, "No se pudo abrir la fuente")
        else:
            self.connection_changed.emit(self.camera_id, "Conectado")

        retry_counter = 0

        while self._running:
            ret, frame = cap.read()

            if not ret:
                retry_counter += 1
                if retry_counter == 1:
                    self.connection_changed.emit(self.camera_id, "Sin señal")
                # Emitir frame negro con aviso
                blank = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(
                    blank, "Sin señal de cámara", (80, 240),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 200), 2, cv2.LINE_AA,
                )
                self.frame_ready.emit(self.camera_id, blank, None)
                self.msleep(200)
                # Intentar reconectar cada 5 s
                if retry_counter % 25 == 0:
                    cap.release()
                    cap = cv2.VideoCapture(self.source)
                continue

            retry_counter = 0

            # Procesar detección
            status, landmarks = self.detector.process_frame(frame)

            # Anotar frame
            annotated = frame.copy()
            annotated = self.detector.draw_landmarks(annotated, landmarks)
            annotated = self.detector.draw_status_overlay(annotated, status)

            # Emitir alertas
            if status.state == PatientState.FALLEN:
                self.alert_ready.emit(Alert(
                    camera_id=self.camera_id,
                    camera_name=self.camera_name,
                    alert_type=AlertType.FALL,
                    message=f"Posible caída detectada en {self.camera_name}",
                ))
            elif status.state == PatientState.BED_EXIT:
                self.alert_ready.emit(Alert(
                    camera_id=self.camera_id,
                    camera_name=self.camera_name,
                    alert_type=AlertType.BED_EXIT,
                    message=f"Paciente salió de la cama en {self.camera_name}",
                ))
            elif status.state == PatientState.RESTLESS:
                self.alert_ready.emit(Alert(
                    camera_id=self.camera_id,
                    camera_name=self.camera_name,
                    alert_type=AlertType.MOVEMENT,
                    message=f"Movimiento excesivo en cama — {self.camera_name}",
                ))

            self.frame_ready.emit(self.camera_id, annotated, status)

        cap.release()

    def stop(self):
        self._running = False
        self.wait(3000)
