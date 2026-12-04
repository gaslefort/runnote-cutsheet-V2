"""Tests unitaires et d'intégration pour SQLiteRepository et les services métier."""

import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runnote.database import SQLiteRepository
from runnote.models import MarkerType, RunStatus
from runnote.services import ExportBackupService, MarkerService, RunService


class TestDatabaseAndServices(unittest.TestCase):
    """Vérifie la persistance SQLite, la gestion des runs, marqueurs, exports et sauvegardes."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)
        self.repo = SQLiteRepository(self.tmp_path / "runnote_test.db")
        self.run_service = RunService(self.repo)
        self.marker_service = MarkerService(self.repo)
        self.export_service = ExportBackupService(self.repo)

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def _create_dummy_video(self, name: str = "2026-11-28 19-27-58.mkv") -> Path:
        video = self.tmp_path / name
        video.write_bytes(b"fake-video-content")
        return video

    def test_import_virtual_rename_never_modifies_disk_file(self) -> None:
        video = self._create_dummy_video()
        run = self.run_service.import_video(str(video), "PB 12")

        self.assertIsNotNone(run.id)
        self.assertEqual(run.display_title(), "PB 12")
        self.assertEqual(run.original_filename, "2026-11-28 19-27-58.mkv")
        self.assertTrue(video.is_file())
        self.assertEqual(video.read_bytes(), b"fake-video-content")

        renamed = self.run_service.rename_virtually(run.id, "PB 12 Final")  # type: ignore[arg-type]
        self.assertEqual(renamed.virtual_alias, "PB 12 Final")
        self.assertTrue(video.is_file())

        with self.assertRaises(ValueError):
            self.run_service.rename_virtually(run.id, "   ")  # type: ignore[arg-type]

        with self.assertRaises(ValueError):
            self.run_service.import_video(str(video), "Doublon")

        with self.assertRaises(FileNotFoundError):
            self.run_service.import_video(str(self.tmp_path / "inexistant.mp4"), "Absent")

    def test_detect_missing_file_and_relocate_preserves_markers_and_notes(self) -> None:
        video = self._create_dummy_video("raw_run.mp4")
        run = self.run_service.import_video(str(video), "Run Importante")
        assert run.id is not None

        self.run_service.save_run_summary(
            run.id,
            run_date="2026-11-29",
            category="Any%",
            run_time="14:22",
            status=RunStatus.PB.value,
            notes="Ne pas perdre ces notes !",
        )
        self.marker_service.create_marker(run.id, 45.0, MarkerType.SPLIT.value, "Boss 1")

        moved_dir = self.tmp_path / "archive"
        moved_dir.mkdir()
        new_video = moved_dir / "raw_run_renamed_on_disk.mp4"
        video.replace(new_video)

        listed = self.run_service.list_runs()
        self.assertFalse(listed[0].is_available)

        relocated = self.run_service.relocate_video(run.id, str(new_video))
        self.assertTrue(relocated.is_available)
        self.assertEqual(relocated.display_title(), "Run Importante")
        self.assertEqual(relocated.notes, "Ne pas perdre ces notes !")
        self.assertEqual(relocated.original_filename, "raw_run_renamed_on_disk.mp4")
        self.assertEqual(len(self.marker_service.list_markers(run.id)), 1)

    def test_remove_from_library_keeps_disk_file_and_cascades_markers(self) -> None:
        video = self._create_dummy_video("keep_me.mov")
        run = self.run_service.import_video(str(video), "À retirer")
        assert run.id is not None
        self.marker_service.create_marker(run.id, 10.0, MarkerType.CLIP.value, "Intro")

        self.run_service.remove_from_library(run.id)
        self.assertTrue(video.is_file())
        self.assertEqual(self.run_service.list_runs(), [])
        self.assertEqual(self.repo.get_markers_for_run(run.id), [])

    def test_legacy_database_migration_preserves_existing_runs(self) -> None:
        legacy_db = self.tmp_path / "legacy_v2_inc1.db"
        video = self._create_dummy_video("old.mp4")
        conn = sqlite3.connect(legacy_db)
        conn.execute(
            """
            CREATE TABLE runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_filename TEXT NOT NULL,
                file_path TEXT NOT NULL UNIQUE,
                virtual_alias TEXT NOT NULL,
                run_date TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'À analyser',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO runs (original_filename, file_path, virtual_alias, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("old.mp4", str(video.resolve()), "Ancienne Run", "2026-11-29T10:00:00", "2026-11-29T10:00:00"),
        )
        conn.commit()
        conn.close()

        migrated_repo = SQLiteRepository(legacy_db)
        runs = migrated_repo.get_all_runs()
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0].virtual_alias, "Ancienne Run")
        self.assertEqual(runs[0].last_position_seconds, 0.0)
        self.assertEqual(runs[0].run_time, "")

    def test_playback_position_save_and_clamp(self) -> None:
        video = self._create_dummy_video()
        run = self.run_service.import_video(str(video), "Resume")
        assert run.id is not None

        self.assertEqual(self.run_service.save_playback_position(run.id, -10.0), 0.0)
        self.assertEqual(
            self.run_service.save_playback_position(run.id, float("nan")), 0.0
        )
        self.assertEqual(self.run_service.save_playback_position(run.id, 125.432), 125.43)
        reloaded = self.run_service.get_run(run.id)
        assert reloaded is not None
        self.assertEqual(reloaded.last_position_seconds, 125.43)

    def test_marker_count_filter_and_sqlite_optimizations(self) -> None:
        video = self._create_dummy_video("counts.mp4")
        run = self.run_service.import_video(str(video), "Counts")
        assert run.id is not None

        self.marker_service.create_marker(run.id, 10.0, MarkerType.SPLIT.value, "Split 1")
        self.marker_service.create_marker(run.id, 20.0, MarkerType.RESET.value, "Reset")
        self.marker_service.create_marker(run.id, 30.0, MarkerType.SPLIT.value, "Split 2")

        self.assertEqual(self.marker_service.count_markers(run.id), 3)
        self.assertEqual(
            self.marker_service.count_markers(run.id, MarkerType.SPLIT.value), 2
        )
        filtered = self.marker_service.list_markers(run.id, MarkerType.SPLIT.value)
        self.assertEqual([marker.label for marker in filtered], ["Split 1", "Split 2"])

        conn = sqlite3.connect(self.repo.db_path)
        try:
            journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            indexes = {
                row[1] for row in conn.execute("PRAGMA index_list('markers')").fetchall()
            }
        finally:
            conn.close()
        self.assertEqual(journal_mode.lower(), "wal")
        self.assertIn("idx_markers_run_time", indexes)
        self.assertIn("idx_markers_run_type", indexes)

    def test_markers_crud_sorting_filter_and_validation(self) -> None:
        video = self._create_dummy_video()
        run = self.run_service.import_video(str(video), "Markers Run")
        assert run.id is not None

        m_late = self.marker_service.create_marker(run.id, 180.0, MarkerType.RESET.value, "Fin")
        m_early = self.marker_service.create_marker(run.id, 12.5, MarkerType.SPLIT.value, "Début")

        ordered = self.marker_service.list_markers(run.id)
        self.assertEqual([m.id for m in ordered], [m_early.id, m_late.id])
        self.assertEqual(len(self.marker_service.list_markers(run.id, MarkerType.SPLIT.value)), 1)

        m_early.label = "Début corrigé"
        m_early.description = "Saut parfait"
        self.marker_service.edit_marker(m_early)
        self.assertEqual(
            self.marker_service.list_markers(run.id, MarkerType.SPLIT.value)[0].label,
            "Début corrigé",
        )

        self.marker_service.remove_marker(m_late.id)  # type: ignore[arg-type]
        self.assertEqual(len(self.marker_service.list_markers(run.id)), 1)

        with self.assertRaises(ValueError):
            self.marker_service.create_marker(run.id, -1.0, MarkerType.CLIP.value, "Négatif")
        with self.assertRaises(ValueError):
            self.marker_service.create_marker(run.id, float("nan"), MarkerType.CLIP.value, "NaN")
        with self.assertRaises(ValueError):
            self.marker_service.create_marker(run.id, float("inf"), MarkerType.CLIP.value, "Infini")
        with self.assertRaises(ValueError):
            self.marker_service.create_marker(run.id, 5.0, MarkerType.CLIP.value, "   ")
        with self.assertRaises(ValueError):
            self.marker_service.create_marker(run.id, 5.0, "Inconnu", "Label")

    def test_exports_and_backup_restore(self) -> None:
        video = self._create_dummy_video("session.mkv")
        run = self.run_service.import_video(str(video), "PB Session")
        assert run.id is not None

        self.run_service.save_run_summary(
            run.id,
            run_date="2026-11-29",
            category="100%",
            run_time="42:24",
            status=RunStatus.PB.value,
            notes="Très propre sur la fin.",
        )
        self.marker_service.create_marker(
            run.id, 95.5, MarkerType.EFFET.value, "Zoom | boss", "Ralenti 50%"
        )

        json_path = self.export_service.export_json(run.id, self.tmp_path / "exports" / "run.json")
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["run"]["virtual_alias"], "PB Session")
        self.assertEqual(payload["run"]["run_time"], "42:24")
        self.assertEqual(payload["markers"][0]["timecode"], "01:35.5")

        md_path = self.export_service.export_markdown(run.id, self.tmp_path / "exports" / "run.md")
        md = md_path.read_text(encoding="utf-8")
        self.assertIn("# PB Session", md)
        self.assertIn("Zoom \\| boss", md)

        backup_path = self.export_service.backup_database(self.tmp_path / "backup.db")
        self.assertTrue(backup_path.is_file())

        bad_file = self.tmp_path / "corrupt.db"
        bad_file.write_text("pas une base sqlite", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.export_service.restore_database(bad_file)

        foreign_db = self.tmp_path / "foreign.db"
        fconn = sqlite3.connect(foreign_db)
        fconn.execute("CREATE TABLE other (id INTEGER)")
        fconn.commit()
        fconn.close()
        with self.assertRaises(ValueError):
            self.export_service.restore_database(foreign_db)

        self.run_service.remove_from_library(run.id)
        self.assertEqual(self.run_service.list_runs(), [])

        self.export_service.restore_database(backup_path)
        restored = self.run_service.list_runs()
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0].run_time, "42:24")
        self.assertEqual(len(self.marker_service.list_markers(restored[0].id)), 1)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
