from dataclasses import dataclass, field
from typing import Dict, Optional, Text, Literal
from datetime import datetime
from enum import Enum


class PatientState(Enum):
    UNKNOWN    = "Desconocido"
    STANDING   = "De pie"
    SITTING    = "Sentado"
    LYING      = "Acostado"
    RESTLESS   = "Movimiento excesivo en cama"
    FALLEN     = "\u00a1CA\u00cdDA DETECTADA!"
    BED_EXIT   = "\u00a1Sali\u00f3 de la cama!"
    NO_DETECT  = "Sin detecci\u00f3n"


class AlertType(Enum):
    FALL     = "CA\u00cdDA"
    BED_EXIT = "SALIDA DE CAMA"
    MOVEMENT = "MOVIMIENTO"
    INFO     = "INFO"


@dataclass
class PatientStatus:
    state:       PatientState       = PatientState.UNKNOWN
    body_angle:  float              = 0.0
    confidence:  float              = 0.0
    timestamp:   Optional[datetime] = None


@dataclass
class Alert:
    camera_id:   int
    camera_name: str
    alert_type:  AlertType
    message:     str
    timestamp:   datetime = field(default_factory=datetime.now)

    def __str__(self) -> str:
        t = self.timestamp.strftime("%H:%M:%S")
        return f"[{t}] {self.camera_name} \u2014 {self.alert_type.value}: {self.message}"


@dataclass
class KnownFace:
    label:        Text
    position:     Optional[Dict[Literal["x", "y", "w", "h"], int]] = None
    was_found:    bool              = False
    was_notified: bool              = False
    timestamp:    Optional[datetime] = None
    was_located:  bool              = False
