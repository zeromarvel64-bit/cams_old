from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QScrollArea, QFrame, QPushButton,
)
from PyQt5.QtCore import Qt, pyqtSlot
from PyQt5.QtGui import QFont

from app.models import Alert, AlertType

MAX_ALERTS = 60

ALERT_COLORS: dict[AlertType, str] = {
    AlertType.FALL:     "#e74c3c",
    AlertType.BED_EXIT: "#e67e22",
    AlertType.MOVEMENT: "#f39c12",
    AlertType.INFO:     "#3498db",
}

ALERT_ICONS: dict[AlertType, str] = {
    AlertType.FALL:     "🆘",
    AlertType.BED_EXIT: "🚶",
    AlertType.MOVEMENT: "⚠",
    AlertType.INFO:     "ℹ",
}


class AlertItem(QFrame):
    def __init__(self, alert: Alert, parent=None):
        super().__init__(parent)
        color = ALERT_COLORS.get(alert.alert_type, "#3498db")
        icon  = ALERT_ICONS.get(alert.alert_type, "•")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)

        header = QLabel(f"{icon}  {alert.alert_type.value}  —  {alert.camera_name}")
        header.setStyleSheet(f"color:{color}; font-weight:bold; font-size:12px;")

        msg = QLabel(alert.message)
        msg.setWordWrap(True)
        msg.setStyleSheet("color:#dfe6e9; font-size:11px;")

        time_lbl = QLabel(alert.timestamp.strftime("%d/%m/%Y  %H:%M:%S"))
        time_lbl.setStyleSheet("color:#7f8c8d; font-size:10px;")

        layout.addWidget(header)
        layout.addWidget(msg)
        layout.addWidget(time_lbl)

        self.setStyleSheet(
            f"background:#1e2d3d; border-left:4px solid {color};"
            "border-radius:4px; margin:2px 0;"
        )


class AlertPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._count = 0
        self._setup_ui()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # Encabezado
        hdr = QHBoxLayout()
        title = QLabel("🔔  ALERTAS")
        title.setStyleSheet(
            "color:white; font-weight:bold; font-size:14px; padding:4px;"
        )
        self._count_lbl = QLabel("0 alertas")
        self._count_lbl.setStyleSheet("color:#7f8c8d; font-size:11px;")

        clear_btn = QPushButton("Limpiar")
        clear_btn.setFixedSize(70, 26)
        clear_btn.setStyleSheet(
            "background:#c0392b; color:white; border:none; border-radius:4px; font-size:11px;"
        )
        clear_btn.clicked.connect(self.clear)

        hdr.addWidget(title)
        hdr.addStretch()
        hdr.addWidget(clear_btn)

        # Área desplazable
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("border:none; background:#16213e;")

        self._container = QWidget()
        self._container.setStyleSheet("background:#16213e;")
        self._items_layout = QVBoxLayout(self._container)
        self._items_layout.setAlignment(Qt.AlignTop)
        self._items_layout.setSpacing(4)
        self._items_layout.setContentsMargins(2, 2, 2, 2)
        self._scroll.setWidget(self._container)

        root.addLayout(hdr)
        root.addWidget(self._count_lbl)
        root.addWidget(self._scroll)

        self.setStyleSheet("background:#16213e; border-radius:6px;")
        self.setMinimumWidth(270)

    # ------------------------------------------------------------------

    @pyqtSlot(object)
    def add_alert(self, alert: Alert):
        item = AlertItem(alert)
        self._items_layout.insertWidget(0, item)
        self._count += 1
        self._count_lbl.setText(f"{self._count} alertas")

        # Limitar a MAX_ALERTS elementos visibles
        while self._items_layout.count() > MAX_ALERTS:
            last = self._items_layout.takeAt(self._items_layout.count() - 1)
            if last.widget():
                last.widget().deleteLater()

    def clear(self):
        while self._items_layout.count():
            item = self._items_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._count = 0
        self._count_lbl.setText("0 alertas")
