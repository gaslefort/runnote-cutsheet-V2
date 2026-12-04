"""Services métier de RunNote & CutSheet (V2) : gestion des runs et des vidéos locales."""

from datetime import datetime
import json
import math
from pathlib import Path
from typing import Optional

from .database import SQLiteRepository
from .models import (
    Marker,
    MarkerType,
    RunStatus,
    VideoRun,
    current_iso_timestamp,
    format_seconds,
    format_seconds_precise,
)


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
        value = float(position_seconds)
        if not math.isfinite(value):
            value = 0.0
        clamped = max(0.0, round(value, 2))
        self.repo.update_run_position(run_id, clamped)
        return clamped

    def save_run_summary(
        self,
        run_id: int,
        run_date: str,
        category: str,
        run_time: str,
        status: str,
        notes: str,
    ) -> VideoRun:
        """Enregistre la fiche d'analyse d'une run dans SQLite."""
        run = self.repo.get_run_by_id(run_id)
        if run is None:
            raise LookupError(f"Run introuvable (id={run_id}).")

        valid_statuses = {item.value for item in RunStatus}
        clean_status = status.strip() or RunStatus.A_ANALYSER.value
        if clean_status not in valid_statuses:
            raise ValueError(f"Statut invalide : {clean_status}")

        run.run_date = run_date.strip()
        run.category = category.strip()
        run.run_time = run_time.strip()
        run.status = clean_status
        run.notes = notes.rstrip()
        self.repo.update_run_summary(run)
        run.check_file_exists()
        return run

    def remove_from_library(self, run_id: int) -> None:
        """Retire l'entrée de la base SQLite sans jamais supprimer la vidéo du disque dur."""
        self.repo.delete_run(run_id)


class MarkerService:
    """Orchestre l'ajout, la modification, la suppression et le tri des marqueurs temporels."""

    VALID_TYPES = tuple(item.value for item in MarkerType)

    def __init__(self, repo: SQLiteRepository) -> None:
        self.repo = repo

    @classmethod
    def _normalize_fields(
        cls,
        time_seconds: float,
        marker_type: str,
        label: str,
        description: str,
    ) -> tuple[float, str, str, str]:
        try:
            value = float(time_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("Le temps d'un marqueur doit être un nombre.") from exc
        if not math.isfinite(value):
            raise ValueError("Le temps d'un marqueur doit être un nombre fini.")
        clean_time = round(value, 2)
        if clean_time < 0:
            raise ValueError("Le temps d'un marqueur doit être positif ou nul.")

        clean_type = marker_type.strip() or MarkerType.AUTRE.value
        if clean_type not in cls.VALID_TYPES:
            raise ValueError(
                f"Type de marqueur invalide : {clean_type}. "
                f"Valeurs attendues : {', '.join(cls.VALID_TYPES)}."
            )

        clean_label = label.strip()
        if not clean_label:
            raise ValueError("Le titre du marqueur ne peut pas être vide.")

        return clean_time, clean_type, clean_label, description.strip()

    def create_marker(
        self,
        run_id: int,
        time_seconds: float,
        marker_type: str,
        label: str,
        description: str = "",
    ) -> Marker:
        """Crée et persiste un marqueur temporel associé à une vidéo."""
        if self.repo.get_run_by_id(run_id) is None:
            raise LookupError(f"Impossible d'ajouter un marqueur : run {run_id} introuvable.")

        clean_time, clean_type, clean_label, clean_desc = self._normalize_fields(
            time_seconds, marker_type, label, description
        )
        marker = Marker(
            run_id=run_id,
            time_seconds=clean_time,
            marker_type=clean_type,
            label=clean_label,
            description=clean_desc,
        )
        return self.repo.add_marker(marker)

    def list_markers(
        self, run_id: int, marker_type_filter: Optional[str] = None
    ) -> list[Marker]:
        """Retourne les marqueurs d'une run triés par temps, avec filtre SQL optionnel."""
        if marker_type_filter in self.VALID_TYPES:
            return self.repo.get_markers_for_run(run_id, marker_type_filter)
        return self.repo.get_markers_for_run(run_id)

    def count_markers(
        self, run_id: int, marker_type_filter: Optional[str] = None
    ) -> int:
        """Compte les marqueurs d'une run, avec filtre optionnel."""
        if marker_type_filter in self.VALID_TYPES:
            return self.repo.count_markers_for_run(run_id, marker_type_filter)
        return self.repo.count_markers_for_run(run_id)

    def edit_marker(self, marker: Marker) -> Marker:
        """Valide et enregistre les modifications d'un marqueur existant."""
        if marker.id is None:
            raise ValueError("Identifiant de marqueur manquant.")
        clean_time, clean_type, clean_label, clean_desc = self._normalize_fields(
            marker.time_seconds, marker.marker_type, marker.label, marker.description
        )
        marker.time_seconds = clean_time
        marker.marker_type = clean_type
        marker.label = clean_label
        marker.description = clean_desc
        self.repo.update_marker(marker)
        return marker

    def remove_marker(self, marker_id: int) -> None:
        """Supprime un marqueur temporel de SQLite."""
        self.repo.delete_marker(marker_id)

    @staticmethod
    def format_timecode(seconds: float) -> str:
        """Formate un temps en secondes en MM:SS ou HH:MM:SS."""
        return format_seconds(seconds)


class ExportBackupService:
    """Gère l'export lisible (JSON / Markdown) d'une run et la sauvegarde SQLite."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self.repo = repo

    def _load_run_and_markers(self, run_id: int) -> tuple[VideoRun, list[Marker]]:
        run = self.repo.get_run_by_id(run_id)
        if run is None:
            raise LookupError(f"Export impossible : run {run_id} introuvable.")
        run.check_file_exists()
        markers = self.repo.get_markers_for_run(run_id)
        return run, markers

    @staticmethod
    def _escape_md_cell(value: str) -> str:
        return value.replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>")

    def export_json(self, run_id: int, output_path: Path | str) -> Path:
        """Exporte une run et ses marqueurs dans un fichier JSON structuré (UTF-8)."""
        run, markers = self._load_run_and_markers(run_id)
        payload = {
            "application": "RunNote & CutSheet V2",
            "exported_at": current_iso_timestamp(),
            "run": {
                "id": run.id,
                "virtual_alias": run.display_title(),
                "original_filename": run.original_filename,
                "file_path": run.file_path,
                "file_available": run.is_available,
                "run_date": run.run_date,
                "category": run.category,
                "run_time": run.run_time,
                "status": run.status,
                "last_position_seconds": run.last_position_seconds,
                "last_position_formatted": run.formatted_last_position(),
                "notes": run.notes,
                "created_at": run.created_at,
                "updated_at": run.updated_at,
            },
            "markers": [
                {
                    "id": marker.id,
                    "time_seconds": marker.time_seconds,
                    "timecode": format_seconds_precise(marker.time_seconds),
                    "marker_type": marker.marker_type,
                    "label": marker.label,
                    "description": marker.description,
                    "created_at": marker.created_at,
                }
                for marker in markers
            ],
        }
        dest = Path(output_path).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return dest

    def export_markdown(self, run_id: int, output_path: Path | str) -> Path:
        """Exporte la fiche de synthèse et les marqueurs d'une run en Markdown lisible."""
        run, markers = self._load_run_and_markers(run_id)
        lines = [
            f"# {run.display_title()}",
            "",
            "## Fiche de la run",
            f"- **Date** : {run.run_date or '—'}",
            f"- **Catégorie / Mode** : {run.category or '—'}",
            f"- **Temps / Résultat** : {run.run_time or '—'}",
            f"- **Statut** : {run.status}",
            f"- **Fichier vidéo d'origine** : `{run.original_filename}`",
            f"- **Chemin local** : `{run.file_path}`",
            f"- **Disponibilité disque** : {'Disponible' if run.is_available else 'Introuvable'}",
            f"- **Dernière position lue** : {run.formatted_last_position()}",
            "",
            "## Notes de synthèse",
            run.notes.strip() if run.notes.strip() else "_Aucune note enregistrée._",
            "",
            f"## Marqueurs temporels ({len(markers)})",
        ]

        if not markers:
            lines.append("_Aucun marqueur enregistré pour cette run._")
        else:
            lines.extend(
                [
                    "| Timecode | Type | Titre | Description |",
                    "| :--- | :--- | :--- | :--- |",
                ]
            )
            for marker in markers:
                tc = format_seconds_precise(marker.time_seconds)
                mtype = self._escape_md_cell(marker.marker_type)
                label = self._escape_md_cell(marker.label)
                desc = self._escape_md_cell(marker.description) if marker.description else "—"
                lines.append(f"| `{tc}` | {mtype} | {label} | {desc} |")

        lines.append("")
        dest = Path(output_path).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("\n".join(lines), encoding="utf-8")
        return dest

    def backup_database(self, dest_path: Path | str) -> Path:
        """Crée une copie de sauvegarde saine de la base SQLite locale."""
        return self.repo.backup_to(dest_path)

    def restore_database(self, src_path: Path | str) -> None:
        """Restaure une sauvegarde SQLite préalablement validée."""
        self.repo.restore_from(src_path)
