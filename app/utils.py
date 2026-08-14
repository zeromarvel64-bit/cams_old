import cv2
import numpy as np


# Función para agregar un borde alrededor de cada cuadro de la cámara
def add_border_with_text(frame, text):
    bordered_frame = cv2.copyMakeBorder(frame, 50, 10, 10, 10, cv2.BORDER_CONSTANT, value=[255, 255, 255])

    # Poner el texto en la parte superior del frame
    font = cv2.FONT_HERSHEY_SIMPLEX
    text_color = (0, 0, 0)  # Color negro para el texto
    font_scale = 1
    thickness = 2
    text_size = cv2.getTextSize(text, font, font_scale, thickness)[0]

    # Poner el texto centrado en la parte superior
    text_x = (bordered_frame.shape[1] - text_size[0]) // 2
    text_y = 30  # Espacio arriba para el texto
    cv2.putText(bordered_frame, text, (text_x, text_y), font, font_scale, text_color, thickness)

    return bordered_frame


# Función para redimensionar todas las imágenes de una fila al mismo ancho
def resize_to_same_width(frames):
    widths = [frame.shape[1] for frame in frames]
    min_width = min(widths)
    resized_frames = [cv2.resize(frame, (min_width, frame.shape[0])) for frame in frames]
    return resized_frames


# Función para redimensionar la imagen combinada a las dimensiones de la pantalla
def resize_to_screen(frame, screen_width, screen_height):
    h, w = frame.shape[:2]
    scale_w = screen_width / w
    scale_h = screen_height / h
    scale = min(scale_w, scale_h)
    resized_frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
    return resized_frame
