import math
import numpy as np
import cv2

from app.utils import add_border_with_text, resize_to_same_width, resize_to_screen
from app.detection import detect_patient_activity


# Función para mostrar la cuadrícula de cámaras
def show_camera_grid(cantidad):
    # Crear capturas de video para cada cámara (usar la cámara web como primera referencia)
    caps = [cv2.VideoCapture(0)]
    caps.extend([cv2.VideoCapture(f'rtsp://camera{cam}_url') for cam in range(2, cantidad + 1)])

    num_cams = len(caps)
    grid_size = math.ceil(math.sqrt(num_cams))

    screen_width = 1366
    screen_height = 768

    room_names = [f"Habitación {i + 1}" for i in range(num_cams)]
    last_activity_status = [""] * num_cams  # Estado previo de cada cámara

    while True:
        frames = []
        activity_status = []  # Lista para almacenar el estado de actividad de cada cámara

        for i, cap in enumerate(caps):
            ret, frame = cap.read()
            if ret:
                # Detectar si el paciente está activo
                if detect_patient_activity(frame):
                    activity_status.append(f"{room_names[i]}: Paciente activo")
                else:
                    activity_status.append(f"{room_names[i]}: Paciente inactivo")

                # Agregar un borde y el nombre de la habitación
                frame_with_border = add_border_with_text(frame, room_names[i])
                frames.append(frame_with_border)
            else:
                empty_frame = np.zeros((480, 640, 3), dtype=np.uint8)
                frame_with_border = add_border_with_text(empty_frame, room_names[i])
                frames.append(frame_with_border)
                activity_status.append(f"{room_names[i]}: Cámara desconectada")

        # Mostrar solo los estados de actividad que han cambiado
        for i, status in enumerate(activity_status):
            if status != last_activity_status[i]:  # Comparar con el estado previo
                print(status)
                last_activity_status[i] = status  # Actualizar el estado previo

        grid = []
        for i in range(0, num_cams, grid_size):
            row_frames = frames[i:i + grid_size]
            if row_frames:
                row_frames = resize_to_same_width(row_frames)
                grid.append(np.hstack(row_frames))

        if grid:
            combined = np.vstack(grid)
        else:
            combined = np.zeros((screen_height, screen_width, 3), dtype=np.uint8)

        resized_combined = resize_to_screen(combined, screen_width, screen_height)

        cv2.imshow("Monitor de Cámaras", resized_combined)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    for cap in caps:
        cap.release()
    cv2.destroyAllWindows()
