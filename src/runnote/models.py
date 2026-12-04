"""Modèles de données métier pour RunNote & CutSheet (V2)."""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import math
from pathlib import Path
from typing import Optional


def current_iso_timestamp() -> str:
    """Retourne l'horodatage courant au format ISO 8601 (UTC, sans microsecondes)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def format_iso_datetime_for_display(value: str) -> str:
    """Formate un horodatage ISO 8601 pour l'affichage local (jj/mm/aaaa hh:mm)."""
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    return parsed.strftime("%d/%m/%Y %H:%M")


def format_seconds(seconds: float) -> str:
    """Formate une durée en secondes vers MM:SS ou HH:MM:SS."""
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_seconds_precise(seconds: float) -> str:
    """Formate un temps en secondes en conservant les dixièmes s'ils existent."""
    clamped = max(0.0, round(float(seconds), 2))
    whole = int(clamped)
    tenths = round((clamped - whole) * 10)
    if tenths == 10:
        whole += 1
        tenths = 0
    base = format_seconds(whole)
    return f"{base}.{tenths}" if tenths > 0 else base


def parse_timecode(raw: str) -> float:
    """Convertit un timecode saisi (ex. '02:15', '01:02:15.5' ou '135.5') en secondes."""
    cleaned = raw.strip().replace(",", ".")
    if not cleaned:
        raise ValueError("Le timecode ne peut pas être vide.")

    if ":" not in cleaned:
        try:
            value = float(cleaned)
        except ValueError as exc:
            raise ValueError(f"Timecode invalide : « {raw} ».") from exc
        if not math.isfinite(value) or value < 0:
            raise ValueError("Le temps doit être un nombre positif ou nul.")
        return round(value, 2)

    parts = cleaned.split(":")
    if len(parts) not in (2, 3):
        raise ValueError("Format attendu : MM:SS, HH:MM:SS ou secondes (ex. 02:15).")

    try:
        secs = float(parts[-1])
        mins = int(parts[-2])
        hours = int(parts[0]) if len(parts) == 3 else 0
    except ValueError as exc:
        raise ValueError(f"Timecode invalide : « {raw} ».") from exc

    if not math.isfinite(secs) or hours < 0 or mins < 0 or secs < 0 or secs >= 60:
        raise ValueError("Les minutes et secondes doivent être positives (secondes < 60).")
    if len(parts) == 3 and mins >= 60:
        raise ValueError("En format HH:MM:SS, les minutes doivent être inférieures à 60.")

    return round(hours * 3600 + mins * 60 + secs, 2)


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
    run_time: str = ""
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
