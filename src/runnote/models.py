"""Modèles de données métier pour RunNote & CutSheet (V2)."""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional


def current_iso_timestamp() -> str:
    """Retourne l'horodatage courant au format ISO 8601 (UTC, sans microsecondes)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def format_seconds(seconds: float) -> str:
    """Formate une durée en secondes vers MM:SS ou HH:MM:SS."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class MarkerType(str, Enum):
    """Types disponibles pour un marqueur temporel."""

    SPLIT = "Split"
    RESET = "Reset"
    CLIP = "Clip"
    EFFET = "Effet"
    AUTRE = "Autre"


class RunStatus(str, Enum):
    """Statuts possibles pour la fiche d'analyse d'une run."""

    A_ANALYSER = "À analyser"
    PB = "PB"
    RESET = "Reset"
    TERMINEE = "Terminée"


@dataclass
class VideoRun:
    """Représente une vidéo locale référencée dans l'application (sans copier le fichier)."""

    original_filename: str
    file_path: str
    virtual_alias: str
    id: Optional[int] = None
    run_date: str = ""
    category: str = ""
    status: str = RunStatus.A_ANALYSER.value
    notes: str = ""
    last_position_seconds: float = 0.0
    created_at: str = ""
    updated_at: str = ""
    is_available: bool = True

    def display_title(self) -> str:
        """Retourne l'alias virtuel défini par l'utilisateur ou le nom d'origine."""
        alias = self.virtual_alias.strip()
        return alias if alias else self.original_filename

    def formatted_last_position(self) -> str:
        """Retourne la dernière position de lecture formatée (MM:SS ou HH:MM:SS)."""
        return format_seconds(self.last_position_seconds)

    def check_file_exists(self) -> bool:
        """Vérifie sans modifier le disque si le fichier vidéo d'origine existe."""
        self.is_available = Path(self.file_path).is_file()
        return self.is_available


@dataclass
class Marker:
    """Représente un marqueur temporel associé à une vidéo locale."""

    run_id: int
    time_seconds: float
    marker_type: str = MarkerType.SPLIT.value
    label: str = ""
    description: str = ""
    id: Optional[int] = None
    created_at: str = ""

    def formatted_timecode(self) -> str:
        """Retourne le temps du marqueur formaté pour l'affichage."""
        return format_seconds(self.time_seconds)
