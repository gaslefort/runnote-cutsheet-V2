"""Couche d'accès aux données SQLite (Repository / DAO) pour RunNote & CutSheet (V2)."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator, Optional

from .models import Marker, VideoRun, current_iso_timestamp


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS runs (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    original_filename     TEXT NOT NULL,
    file_path             TEXT NOT NULL UNIQUE,
    virtual_alias         TEXT NOT NULL,
    run_date              TEXT NOT NULL DEFAULT '',
    category              TEXT NOT NULL DEFAULT '',
    run_time              TEXT NOT NULL DEFAULT '',
    status                TEXT NOT NULL DEFAULT 'À analyser',
    notes                 TEXT NOT NULL DEFAULT '',
    last_position_seconds REAL NOT NULL DEFAULT 0.0,
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS markers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL,
    time_seconds REAL NOT NULL CHECK (time_seconds >= 0),
    marker_type  TEXT NOT NULL,
    label        TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_markers_run_time
    ON markers(run_id, time_seconds);
CREATE INDEX IF NOT EXISTS idx_markers_run_type
    ON markers(run_id, marker_type);
"""


class SQLiteRepository:
    """Gère toute la persistance locale dans une base SQLite (zéro binaire vidéo stocké)."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Ouvre une connexion SQLite avec clés étrangères activées et commit/rollback automatique."""
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        if str(self.db_path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Crée les tables runs et markers si besoin et applique les migrations légères."""
        migrations = (
            ("last_position_seconds", "REAL NOT NULL DEFAULT 0.0"),
            ("run_time", "TEXT NOT NULL DEFAULT ''"),
        )
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(runs)").fetchall()
            }
            for col_name, col_def in migrations:
                if col_name not in columns:
                    conn.execute(f"ALTER TABLE runs ADD COLUMN {col_name} {col_def}")

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> VideoRun:
        return VideoRun(
            id=row["id"],
            original_filename=row["original_filename"],
            file_path=row["file_path"],
            virtual_alias=row["virtual_alias"],
            run_date=row["run_date"],
            category=row["category"],
            run_time=row["run_time"],
            status=row["status"],
            notes=row["notes"],
            last_position_seconds=float(row["last_position_seconds"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_marker(row: sqlite3.Row) -> Marker:
        return Marker(
            id=row["id"],
            run_id=row["run_id"],
            time_seconds=row["time_seconds"],
            marker_type=row["marker_type"],
            label=row["label"],
            description=row["description"],
            created_at=row["created_at"],
        )

    # --- Opérations sur les runs (vidéos locales référencées) ---

    def create_run(self, run: VideoRun) -> VideoRun:
        """Enregistre une nouvelle vidéo locale en base et retourne l'entité avec son id."""
        now = current_iso_timestamp()
        created_at = run.created_at or now
        updated_at = run.updated_at or now
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO runs (
                        original_filename, file_path, virtual_alias,
                        run_date, category, run_time, status, notes,
                        last_position_seconds, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run.original_filename,
                        run.file_path,
                        run.virtual_alias,
                        run.run_date,
                        run.category,
                        run.run_time,
                        run.status,
                        run.notes,
                        max(0.0, float(run.last_position_seconds)),
                        created_at,
                        updated_at,
                    ),
                )
                run.id = cursor.lastrowid
                run.created_at = created_at
                run.updated_at = updated_at
                return run
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Cette vidéo est déjà enregistrée dans la bibliothèque : {run.file_path}"
            ) from exc

    def get_all_runs(self) -> list[VideoRun]:
        """Retourne toutes les runs enregistrées, de la plus récente à la plus ancienne."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()
            return [self._row_to_run(row) for row in rows]

    def get_run_by_id(self, run_id: int) -> Optional[VideoRun]:
        """Retourne une run par son identifiant ou None si absente."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            return self._row_to_run(row) if row else None

    def get_run_by_path(self, file_path: str) -> Optional[VideoRun]:
        """Recherche une run par son chemin disque exact."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM runs WHERE file_path = ?", (file_path,)
            ).fetchone()
            return self._row_to_run(row) if row else None

    def update_run_alias(self, run_id: int, new_alias: str) -> None:
        """Met à jour uniquement l'alias virtuel d'une run dans SQLite."""
        now = current_iso_timestamp()
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET virtual_alias = ?, updated_at = ? WHERE id = ?",
                (new_alias, now, run_id),
            )

    def update_run_position(self, run_id: int, position_seconds: float) -> None:
        """Enregistre la dernière position de lecture (en secondes) pour reprendre plus tard."""
        clamped = max(0.0, float(position_seconds))
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET last_position_seconds = ? WHERE id = ?",
                (clamped, run_id),
            )

    def update_run_path(self, run_id: int, new_path: str, new_filename: str) -> None:
        """Met à jour le chemin sur disque lors d'une relocalisation (préserve alias et marqueurs)."""
        now = current_iso_timestamp()
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE runs
                    SET file_path = ?, original_filename = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (new_path, new_filename, now, run_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                f"Un autre élément de la bibliothèque pointe déjà vers : {new_path}"
            ) from exc

    def update_run_summary(self, run: VideoRun) -> None:
        """Enregistre la fiche de synthèse (date, catégorie, temps, statut, notes) d'une run."""
        if run.id is None:
            raise ValueError("Impossible de mettre à jour une run sans identifiant.")
        now = current_iso_timestamp()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE runs
                SET virtual_alias = ?, run_date = ?, category = ?, run_time = ?,
                    status = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    run.virtual_alias,
                    run.run_date,
                    run.category,
                    run.run_time,
                    run.status,
                    run.notes,
                    now,
                    run.id,
                ),
            )
            run.updated_at = now

    def delete_run(self, run_id: int) -> None:
        """Retire une run de SQLite (les marqueurs suivent en cascade, le fichier disque reste intact)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))

    # --- Opérations sur les marqueurs temporels ---

    def add_marker(self, marker: Marker) -> Marker:
        """Ajoute un marqueur temporel lié à une run."""
        now = current_iso_timestamp()
        created_at = marker.created_at or now
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO markers (run_id, time_seconds, marker_type, label, description, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    marker.run_id,
                    marker.time_seconds,
                    marker.marker_type,
                    marker.label,
                    marker.description,
                    created_at,
                ),
            )
            marker.id = cursor.lastrowid
            marker.created_at = created_at
            return marker

    def get_markers_for_run(
        self, run_id: int, marker_type_filter: Optional[str] = None
    ) -> list[Marker]:
        """Retourne les marqueurs d'une run triés chronologiquement, avec filtre SQL optionnel."""
        query = "SELECT * FROM markers WHERE run_id = ?"
        params: list[object] = [run_id]
        if marker_type_filter:
            query += " AND marker_type = ?"
            params.append(marker_type_filter)
        query += " ORDER BY time_seconds ASC, id ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_marker(row) for row in rows]

    def count_markers_for_run(
        self, run_id: int, marker_type_filter: Optional[str] = None
    ) -> int:
        """Compte les marqueurs d'une run sans charger leurs objets en mémoire."""
        query = "SELECT COUNT(*) FROM markers WHERE run_id = ?"
        params: list[object] = [run_id]
        if marker_type_filter:
            query += " AND marker_type = ?"
            params.append(marker_type_filter)
        with self._connect() as conn:
            row = conn.execute(query, params).fetchone()
            return int(row[0]) if row else 0

    def update_marker(self, marker: Marker) -> None:
        """Met à jour un marqueur existant."""
        if marker.id is None:
            raise ValueError("Impossible de modifier un marqueur sans identifiant.")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE markers
                SET time_seconds = ?, marker_type = ?, label = ?, description = ?
                WHERE id = ?
                """,
                (
                    marker.time_seconds,
                    marker.marker_type,
                    marker.label,
                    marker.description,
                    marker.id,
                ),
            )

    def delete_marker(self, marker_id: int) -> None:
        """Supprime un marqueur par son identifiant."""
        with self._connect() as conn:
            conn.execute("DELETE FROM markers WHERE id = ?", (marker_id,))

    # --- Sauvegarde et restauration SQLite ---

    def backup_to(self, dest_path: Path | str) -> Path:
        """Copie proprement la base SQLite active vers un fichier de sauvegarde."""
        target = Path(dest_path).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as src_conn:
            dst_conn = sqlite3.connect(target)
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        return target

    def restore_from(self, src_path: Path | str) -> None:
        """Vérifie puis restaure une sauvegarde SQLite valide dans la base locale."""
        source = Path(src_path).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(f"Fichier de sauvegarde introuvable : {source}")

        try:
            src_conn = sqlite3.connect(source)
        except sqlite3.Error as exc:
            raise ValueError("Impossible d'ouvrir le fichier comme base SQLite.") from exc

        try:
            integrity = src_conn.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise ValueError("La sauvegarde sélectionnée est corrompue.")
            tables = {
                row[0]
                for row in src_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            if not {"runs", "markers"}.issubset(tables):
                raise ValueError(
                    "Ce fichier SQLite ne correspond pas à une sauvegarde RunNote & CutSheet."
                )

            with self._connect() as dst_conn:
                src_conn.backup(dst_conn)
        except sqlite3.DatabaseError as exc:
            raise ValueError(
                "Le fichier sélectionné n'est pas une base de données SQLite valide."
            ) from exc
        finally:
            src_conn.close()

        # Met à niveau le schéma si la sauvegarde provient d'une version antérieure
        self.init_schema()
