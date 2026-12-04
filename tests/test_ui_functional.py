"""Tests fonctionnels de l'interface PySide6 (lecteur, reprise, marqueurs, fiche, erreurs)."""

from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runnote.database import SQLiteRepository
from runnote.models import MarkerType
from runnote.services import ExportBackupService, MarkerService, RunService
from runnote.ui.main_window import MainWindow


def _build_synthetic_mjpeg_avi(path: Path, seconds: int = 5, fps: int = 10) -> None:
    """Génère une courte vidéo AVI (MJPEG) locale pour tester QtMultimedia sans fichier externe."""
    frames = []
    for idx in range(seconds * fps):
        img = QImage(160, 120, QImage.Format_RGB888)
        img.fill(QColor(25, 60, (idx * 5) % 255))
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "JPG")
        frames.append(bytes(buf.data()))

    movi_chunks = bytearray()
    idx_entries = bytearray()
    offset = 4
    for fr in frames:
        pad = len(fr) % 2
        movi_chunks += b"00dc" + struct.pack("<I", len(fr)) + fr + (b"\x00" * pad)
        idx_entries += struct.pack("<4sIII", b"00dc", 0x10, offset, len(fr))
        offset += 8 + len(fr) + pad

    movi = b"LIST" + struct.pack("<I", 4 + len(movi_chunks)) + b"movi" + movi_chunks
    idx1 = b"idx1" + struct.pack("<I", len(idx_entries)) + idx_entries
    avih = struct.pack(
        "<4sIIIIIIIIIIIIIII",
        b"avih",
        56,
        int(1e6 / fps),
        100000,
        0,
        0x10,
        len(frames),
        0,
        1,
        65536,
        160,
        120,
        0,
        0,
        0,
        0,
    )
    strh = struct.pack(
        "<4sI4s4sIHHIIIIIIIIhhhh",
        b"strh",
        56,
        b"vids",
        b"MJPG",
        0,
        0,
        0,
        0,
        1,
        fps,
        0,
        len(frames),
        65536,
        0,
        0,
        0,
        0,
        160,
        120,
    )
    strf = struct.pack(
        "<4sIIiiHHIIiiII",
        b"strf",
        40,
        40,
        160,
        120,
        1,
        24,
        int.from_bytes(b"MJPG", "little"),
        160 * 120 * 3,
        0,
        0,
        0,
        0,
    )
    strl_data = b"strl" + strh + strf
    strl = b"LIST" + struct.pack("<I", len(strl_data)) + strl_data
    hdrl_data = b"hdrl" + avih + strl
    hdrl = b"LIST" + struct.pack("<I", len(hdrl_data)) + hdrl_data
    riff_body = b"AVI " + hdrl + movi + idx1
    path.write_bytes(b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body)


class TestUIFunctional(unittest.TestCase):
    """Scénarios fonctionnels bout-en-bout sur MainWindow et VideoPlayerWidget."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp_dir.name)
        self.repo = SQLiteRepository(self.tmp_path / "ui_test.db")
        self.run_service = RunService(self.repo)
        self.marker_service = MarkerService(self.repo)
        self.export_service = ExportBackupService(self.repo)
        self.win: MainWindow | None = None

    def tearDown(self) -> None:
        if self.win is not None:
            self.win.close()
            QTest.qWait(50)
        self._tmp_dir.cleanup()

    @staticmethod
    def _wait_until(predicate, timeout_ms: int = 2500) -> bool:
        elapsed = 0
        while elapsed < timeout_ms:
            QTest.qWait(40)
            elapsed += 40
            if predicate():
                return True
        return False

    def test_empty_state_and_live_status_counts(self) -> None:
        self.win = MainWindow(self.run_service, self.marker_service, self.export_service)
        self.assertIs(self.win._library_stack.currentWidget(), self.win._empty_library_widget)
        self.assertEqual(self.win._library_count_label.text(), "0 run")

        video = self.tmp_path / "ui_run.avi"
        _build_synthetic_mjpeg_avi(video, seconds=3, fps=10)
        run = self.run_service.import_video(str(video), "Run UI")
        assert run.id is not None
        self.marker_service.create_marker(run.id, 2.0, MarkerType.SPLIT.value, "Marker 1")

        self.win.refresh_runs_list(select_run_id=run.id)
        self.assertIs(self.win._library_stack.currentWidget(), self.win._runs_list)
        self.assertEqual(self.win._library_count_label.text(), "1 run")
        self.assertIn("1 marqueur", self.win._status_runs_label.text())

        self.marker_service.create_marker(run.id, 3.0, MarkerType.RESET.value, "Marker 2")
        self.win._marker_panel.refresh_markers()
        self.assertIn("2 marqueurs", self.win._status_runs_label.text())

    def test_volume_percentage_and_arrow_step_when_focused(self) -> None:
        self.win = MainWindow(self.run_service, self.marker_service, self.export_service)
        pw = self.win._player_widget
        self.assertEqual(pw._volume_label.text(), "80 %")

        pw._volume_slider.setFocus()
        QTest.keyClick(pw._volume_slider, Qt.Key_Left)
        self.assertEqual(pw._volume_slider.value(), 79)
        self.assertEqual(pw._volume_label.text(), "79 %")

        QTest.keyClick(pw._volume_slider, Qt.Key_Right)
        self.assertEqual(pw._volume_slider.value(), 80)
        self.assertEqual(pw._volume_label.text(), "80 %")

    def test_resume_playback_and_marker_click_seek(self) -> None:
        vid_a = self.tmp_path / "runA.avi"
        vid_b = self.tmp_path / "runB.avi"
        _build_synthetic_mjpeg_avi(vid_a, seconds=5, fps=10)
        _build_synthetic_mjpeg_avi(vid_b, seconds=5, fps=10)

        run_a = self.run_service.import_video(str(vid_a), "Run A")
        run_b = self.run_service.import_video(str(vid_b), "Run B")
        assert run_a.id is not None and run_b.id is not None

        self.run_service.save_playback_position(run_a.id, 3.0)
        self.run_service.save_playback_position(run_b.id, 1.5)
        self.marker_service.create_marker(run_a.id, 3.6, MarkerType.SPLIT.value, "Boss")

        self.win = MainWindow(self.run_service, self.marker_service, self.export_service)
        pw = self.win._player_widget

        # Row 0 est Run B (id le plus récent), reprise attendue vers 1.5 s
        self.assertTrue(
            self._wait_until(lambda: pw.can_save_position() and pw.current_time_seconds() >= 1.3)
        )
        self.assertIsNotNone(pw._last_valid_frame)

        # Bascule vers Run A (row 1), reprise attendue vers 3.0 s sans écraser Run B
        self.win._runs_list.setCurrentRow(1)
        self.assertTrue(
            self._wait_until(lambda: pw.can_save_position() and pw.current_time_seconds() >= 2.8)
        )
        reloaded_b = self.run_service.get_run(run_b.id)
        assert reloaded_b is not None
        self.assertGreaterEqual(reloaded_b.last_position_seconds, 1.3)

        # Clic sur le marqueur à 3.6 s -> le lecteur doit sauter vers >= 3.4 s
        panel = self.win._marker_panel
        self.assertEqual(panel._markers_list.count(), 1)
        panel._markers_list.itemClicked.emit(panel._markers_list.item(0))
        self.assertTrue(self._wait_until(lambda: pw.current_time_seconds() >= 3.4))

    def test_summary_panel_saves_notes_and_invalid_media_emits_error(self) -> None:
        bad_video = self.tmp_path / "corrupted.mkv"
        bad_video.write_bytes(b"not-a-real-matroska-stream")
        run = self.run_service.import_video(str(bad_video), "Corrompue")
        assert run.id is not None

        with patch("runnote.ui.main_window.QMessageBox.warning") as mock_warning:
            self.win = MainWindow(self.run_service, self.marker_service, self.export_service)
            self.assertTrue(
                self._wait_until(lambda: mock_warning.call_count >= 1, timeout_ms=2000)
            )

        # Vérifie que la fiche de synthèse reste éditable et sauvegardée
        summary = self.win._summary_panel
        summary._category_edit.setText("Glitchless")
        summary._notes_edit.setPlainText("Test note malgré fichier invalide")
        self.assertTrue(summary._is_dirty)
        summary.save_summary()

        saved = self.run_service.get_run(run.id)
        assert saved is not None
        self.assertEqual(saved.category, "Glitchless")
        self.assertEqual(saved.notes, "Test note malgré fichier invalide")

        # Vérifie que le panneau Fiche & Export reste scrollable à taille minimale (1080×680)
        self.win.resize(1080, 680)
        self.win.show()
        self.win._right_tabs.setCurrentIndex(1)
        self.app.processEvents()
        scroll = self.win.findChild(QScrollArea, "SummaryScroll")
        assert scroll is not None
        sb = scroll.verticalScrollBar()
        self.assertGreater(sb.maximum(), 0)
        sb.setValue(sb.maximum())
        self.app.processEvents()
        self.assertTrue(summary._restore_btn.isVisible())

    def test_double_click_rename_triggers_dialog(self) -> None:
        video = self.tmp_path / "rename_test.avi"
        _build_synthetic_mjpeg_avi(video, seconds=2, fps=10)
        run = self.run_service.import_video(str(video), "Ancien Alias")
        assert run.id is not None

        self.win = MainWindow(self.run_service, self.marker_service, self.export_service)
        item = self.win._runs_list.item(0)
        assert item is not None

        with patch("PySide6.QtWidgets.QInputDialog.getText", return_value=("Nouveau Alias Pro", True)):
            self.win._on_run_double_clicked(item)

        updated = self.run_service.get_run(run.id)
        assert updated is not None
        self.assertEqual(updated.virtual_alias, "Nouveau Alias Pro")

    def test_fullscreen_toggle_and_youtube_overlay_controls(self) -> None:
        video = self.tmp_path / "fs_test.avi"
        _build_synthetic_mjpeg_avi(video, seconds=2, fps=10)
        self.run_service.import_video(str(video), "Fullscreen Run")

        self.win = MainWindow(self.run_service, self.marker_service, self.export_service)
        pw = self.win._player_widget
        self.assertIs(pw._controls_overlay.parentWidget(), pw._video_stage)
        self.assertFalse(pw.is_fullscreen())
        self.assertEqual(pw._fullscreen_btn.text(), "Plein écran")

        pw._fullscreen_btn.click()
        self.app.processEvents()
        self.assertTrue(pw.is_fullscreen())
        self.assertEqual(pw._fullscreen_btn.text(), "Quitter")
        self.assertIsNotNone(pw._fullscreen_window)
        self.assertIs(pw._video_stage.parentWidget(), pw._fullscreen_window)

        pw.exit_fullscreen()
        self.app.processEvents()
        self.assertFalse(pw.is_fullscreen())
        self.assertEqual(pw._fullscreen_btn.text(), "Plein écran")
        self.assertIs(pw._video_stage.parentWidget(), pw)


if __name__ == "__main__":
    unittest.main()
