"""Services métier de RunNote & CutSheet (V2) : gestion des runs et des vidéos locales."""

from datetime import datetime
from pathlib import Path
from typing import Optional

from .database import SQLiteRepository
from .models import RunStatus, VideoRun


class RunService:
    """Orchestre le cycle de vie des runs locales sans jamais modifier les fichiers vidéo."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self.repo = repo

    @staticmethod
    def _validate_existing_file(file_path: str) -> Path:
        """Vérifie qu'un chemin désigne un fichier local existant et lisible."""
        candidate = Path(file_path).expanduser().resolve()
        if not candidate.is_file():
            raise FileNotFoundError(f"Fichier vidéo introuvable sur le disque : {candidate}")
        return candidate

    def import_video(self, file_path: str, virtual_alias: str = "") -> VideoRun:
        """Référence une vidéo locale dans SQLite sans la copier ni la renommer sur disque."""
        resolved = self._validate_existing_file(file_path)
        clean_alias = virtual_alias.strip() or resolved.stem

        # Date indicative issue des métadonnées en lecture seule du fichier
        mtime = datetime.fromtimestamp(resolved.stat().st_mtime).strftime("%Y-%m-%d")

        run = VideoRun(
            original_filename=resolved.name,
            file_path=str(resolved),
            virtual_alias=clean_alias,
            run_date=mtime,
            status=RunStatus.A_ANALYSER.value,
        )
        created = self.repo.create_run(run)
        created.is_available = True
        return created

    def list_runs(self) -> list[VideoRun]:
        """Liste toutes les runs et vérifie en temps réel la présence des fichiers sur disque."""
        runs = self.repo.get_all_runs()
        for run in runs:
            run.check_file_exists()
        return runs

    def get_run(self, run_id: int) -> Optional[VideoRun]:
        """Récupère une run par son id et actualise son statut de disponibilité."""
        run = self.repo.get_run_by_id(run_id)
        if run is not None:
            run.check_file_exists()
        return run

    def verify_availability(self, run: VideoRun) -> bool:
        """Vérifie sans altérer le disque si la vidéo liée à la run est toujours accessible."""
        return run.check_file_exists()

    def rename_virtually(self, run_id: int, new_alias: str) -> VideoRun:
        """Modifie uniquement le titre virtuel affiché dans l'application (jamais le fichier réel)."""
        clean_alias = new_alias.strip()
        if not clean_alias:
            raise ValueError("L'alias virtuel ne peut pas être vide.")

        run = self.repo.get_run_by_id(run_id)
        if run is None:
            raise LookupError(f"Run introuvable (id={run_id}).")

        self.repo.update_run_alias(run_id, clean_alias)
        run.virtual_alias = clean_alias
        run.check_file_exists()
        return run

    def relocate_video(self, run_id: int, new_file_path: str) -> VideoRun:
        """Réassocie une run vers un nouvel emplacement disque en conservant alias et marqueurs."""
        resolved = self._validate_existing_file(new_file_path)
        run = self.repo.get_run_by_id(run_id)
        if run is None:
            raise LookupError(f"Run introuvable (id={run_id}).")

        self.repo.update_run_path(run_id, str(resolved), resolved.name)
        updated = self.repo.get_run_by_id(run_id)
        assert updated is not None
        updated.is_available = True
        return updated

    def save_playback_position(self, run_id: int, position_seconds: float) -> float:
        """Mémorise en SQLite l'instant où l'utilisateur s'est arrêté pour reprendre plus tard."""
        clamped = max(0.0, round(float(position_seconds), 2))
        self.repo.update_run_position(run_id, clamped)
        return clamped

    def remove_from_library(self, run_id: int) -> None:
        """Retire l'entrée de la base SQLite sans jamais supprimer la vidéo du disque dur."""
        self.repo.delete_run(run_id)
