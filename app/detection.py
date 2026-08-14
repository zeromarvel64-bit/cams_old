import cv2
import math
import mediapipe as mp
import numpy as np
from collections import deque
from datetime import datetime, timedelta
from app.models import PatientState, PatientStatus


# Umbrales de detección
ANGLE_STANDING    = 35      # ángulo < 35° respecto vertical => de pie
ANGLE_SITTING     = 65      # ángulo 35-65° => sentado
                            # ángulo > 65° => acostado
HISTORY_SIZE      = 40      # frames de historial
FALL_COOLDOWN     = timedelta(seconds=6)
BED_EXIT_COOLDOWN = timedelta(seconds=8)
RESTLESS_COOLDOWN = timedelta(seconds=10)
MIN_VISIBILITY    = 0.35    # confianza mínima de landmark
# Movimiento medio entre frames (unidades normalizadas 0-1).
# 0.018 ≈ 1.8% del tamaño del frame → paciente agitado
RESTLESS_THRESHOLD = 0.018
RESTLESS_WINDOW    = 15     # frames a evaluar para agitación


class PatientDetector:
    """Detecta postura, caídas y salidas de cama usando MediaPipe Pose."""

    def __init__(self, process_every_n: int = 2):
        self._mp_pose = mp.solutions.pose
        self._mp_draw = mp.solutions.drawing_utils
        self.pose = self._mp_pose.Pose(
            static_image_mode=False,
            model_complexity=0,          # modelo lite: más rápido
            smooth_landmarks=True,
            min_detection_confidence=0.45,
            min_tracking_confidence=0.45,
        )
        self.state_history: deque = deque(maxlen=HISTORY_SIZE)
        self.angle_history: deque = deque(maxlen=HISTORY_SIZE)
        # historial de posición del punto medio (hombros + caderas)
        self.pos_history: deque  = deque(maxlen=RESTLESS_WINDOW + 5)
        self._fall_last: datetime | None = None
        self._bed_exit_last: datetime | None = None
        self._restless_last: datetime | None = None
        self._frame_counter: int = 0
        self._process_every_n: int = max(1, process_every_n)
        self._last_result = None          # cache del resultado anterior

    # ------------------------------------------------------------------
    # Utilidades geométricas
    # ------------------------------------------------------------------

    def _lm(self, landmarks, part: mp.solutions.pose.PoseLandmark):
        return landmarks[part.value]

    def _body_angle(self, landmarks) -> float:
        """
        Ángulo del torso respecto al eje vertical (0° = de pie, 90° = acostado).
        Usa el punto medio de hombros y el punto medio de caderas.
        """
        ls = self._lm(landmarks, self._mp_pose.PoseLandmark.LEFT_SHOULDER)
        rs = self._lm(landmarks, self._mp_pose.PoseLandmark.RIGHT_SHOULDER)
        lh = self._lm(landmarks, self._mp_pose.PoseLandmark.LEFT_HIP)
        rh = self._lm(landmarks, self._mp_pose.PoseLandmark.RIGHT_HIP)

        sx = (ls.x + rs.x) / 2
        sy = (ls.y + rs.y) / 2
        hx = (lh.x + rh.x) / 2
        hy = (lh.y + rh.y) / 2

        dx = hx - sx
        dy = hy - sy
        return abs(math.degrees(math.atan2(abs(dx), abs(dy))))

    def _visibility(self, landmarks) -> float:
        """Promedio de visibilidad de landmarks clave."""
        parts = [
            self._mp_pose.PoseLandmark.LEFT_SHOULDER,
            self._mp_pose.PoseLandmark.RIGHT_SHOULDER,
            self._mp_pose.PoseLandmark.LEFT_HIP,
            self._mp_pose.PoseLandmark.RIGHT_HIP,
        ]
        return sum(self._lm(landmarks, p).visibility for p in parts) / len(parts)

    def _body_center(self, landmarks) -> tuple[float, float]:
        """Punto medio global del torso (hombros + caderas)."""
        ls = self._lm(landmarks, self._mp_pose.PoseLandmark.LEFT_SHOULDER)
        rs = self._lm(landmarks, self._mp_pose.PoseLandmark.RIGHT_SHOULDER)
        lh = self._lm(landmarks, self._mp_pose.PoseLandmark.LEFT_HIP)
        rh = self._lm(landmarks, self._mp_pose.PoseLandmark.RIGHT_HIP)
        cx = (ls.x + rs.x + lh.x + rh.x) / 4
        cy = (ls.y + rs.y + lh.y + rh.y) / 4
        return cx, cy

    def _classify_angle(self, angle: float) -> PatientState:
        if angle < ANGLE_STANDING:
            return PatientState.STANDING
        if angle < ANGLE_SITTING:
            return PatientState.SITTING
        return PatientState.LYING

    # ------------------------------------------------------------------
    # Detección de eventos
    # ------------------------------------------------------------------

    def _cooldown_ok(self, last: datetime | None, delta: timedelta) -> bool:
        return last is None or (datetime.now() - last) > delta

    def _detect_restless(self, current_posture: "PatientState") -> bool:
        """
        Agitación: paciente acostado con desplazamiento promedio
        entre frames superior al umbral.
        """
        from app.models import PatientState as PS
        if current_posture != PS.LYING:
            return False
        if len(self.pos_history) < RESTLESS_WINDOW:
            return False
        positions = list(self.pos_history)[-RESTLESS_WINDOW:]
        total = 0.0
        for i in range(1, len(positions)):
            dx = positions[i][0] - positions[i - 1][0]
            dy = positions[i][1] - positions[i - 1][1]
            total += math.sqrt(dx * dx + dy * dy)
        avg_movement = total / (len(positions) - 1)
        return avg_movement > RESTLESS_THRESHOLD and self._cooldown_ok(
            self._restless_last, RESTLESS_COOLDOWN
        )

    def _detect_fall(self) -> bool:
        """
        Caída: el paciente pasó de estar de pie/sentado a acostado
        en los últimos ~1 s de historial.
        """
        if len(self.state_history) < 20:
            return False
        hist = list(self.state_history)
        prev = hist[:15]
        curr = hist[15:]
        was_upright = any(s in (PatientState.STANDING, PatientState.SITTING) for s in prev)
        now_lying   = sum(1 for s in curr if s == PatientState.LYING) >= len(curr) * 0.75
        return was_upright and now_lying and self._cooldown_ok(self._fall_last, FALL_COOLDOWN)

    def _detect_bed_exit(self) -> bool:
        """
        Salida de cama: el paciente estaba acostado y ahora está de pie.
        """
        if len(self.state_history) < 25:
            return False
        hist = list(self.state_history)
        prev = hist[:18]
        curr = hist[18:]
        was_lying    = sum(1 for s in prev if s == PatientState.LYING) >= len(prev) * 0.75
        now_standing = any(s == PatientState.STANDING for s in curr[-5:])
        return was_lying and now_standing and self._cooldown_ok(self._bed_exit_last, BED_EXIT_COOLDOWN)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def process_frame(self, frame: np.ndarray) -> tuple[PatientStatus, object]:
        """Procesa un frame y retorna (PatientStatus, pose_landmarks | None)."""
        self._frame_counter += 1
        status = PatientStatus(timestamp=datetime.now())

        # Saltar frames para reducir carga de CPU
        if self._frame_counter % self._process_every_n != 0 and self._last_result is not None:
            return self._last_result

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self.pose.process(rgb)

        if result.pose_landmarks:
            lm  = result.pose_landmarks.landmark
            vis = self._visibility(lm)

            if vis >= MIN_VISIBILITY:
                angle = self._body_angle(lm)
                status.body_angle  = round(angle, 1)
                status.confidence  = round(vis, 2)

                posture = self._classify_angle(angle)
                self.state_history.append(posture)
                self.angle_history.append(angle)

                # Guardar posición del centro del torso
                cx, cy = self._body_center(lm)
                self.pos_history.append((cx, cy))

                if self._detect_fall():
                    status.state = PatientState.FALLEN
                    self._fall_last = datetime.now()
                elif self._detect_bed_exit():
                    status.state = PatientState.BED_EXIT
                    self._bed_exit_last = datetime.now()
                elif self._detect_restless(posture):
                    status.state = PatientState.RESTLESS
                    self._restless_last = datetime.now()
                else:
                    status.state = posture
            else:
                status.state = PatientState.NO_DETECT
                self.state_history.append(PatientState.UNKNOWN)
        else:
            status.state = PatientState.NO_DETECT
            self.state_history.append(PatientState.UNKNOWN)

        self._last_result = (status, result.pose_landmarks)
        return status, result.pose_landmarks

    def draw_landmarks(self, frame: np.ndarray, pose_landmarks) -> np.ndarray:
        """Dibuja el esqueleto MediaPipe sobre el frame."""
        if pose_landmarks is None:
            return frame
        self._mp_draw.draw_landmarks(
            frame,
            pose_landmarks,
            self._mp_pose.POSE_CONNECTIONS,
            self._mp_draw.DrawingSpec(color=(0, 255, 120), thickness=2, circle_radius=3),
            self._mp_draw.DrawingSpec(color=(255, 100, 0), thickness=2),
        )
        return frame

    def draw_status_overlay(self, frame: np.ndarray, status: PatientStatus) -> np.ndarray:
        """Dibuja un recuadro de estado en la esquina superior izquierda."""
        STATE_COLORS = {
            PatientState.STANDING:  (39,  174,  96),
            PatientState.SITTING:   (41,  128, 185),
            PatientState.LYING:     (142,  68,  173),
            PatientState.RESTLESS:  (243, 156,  18),
            PatientState.FALLEN:    (231,  76,   60),
            PatientState.BED_EXIT:  (230, 126,   34),
            PatientState.NO_DETECT: (127, 140,  141),
            PatientState.UNKNOWN:   (127, 140,  141),
        }
        color = STATE_COLORS.get(status.state, (127, 140, 141))
        text  = status.state.value
        angle_txt = f"Angulo: {status.body_angle:.1f}" if status.body_angle else ""

        cv2.rectangle(frame, (0, 0), (320, 56), (0, 0, 0), -1)
        cv2.rectangle(frame, (0, 0), (320, 56), color, 2)
        cv2.putText(frame, text, (8, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2, cv2.LINE_AA)
        if angle_txt:
            cv2.putText(frame, angle_txt, (8, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
        return frame
