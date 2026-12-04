"""Tests unitaires des modèles métier et des fonctions de timecode."""

from pathlib import Path
import sys
import tempfile
import unittest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runnote.models import (
    Marker,
    VideoRun,
    format_iso_datetime_for_display,
    format_seconds,
    format_seconds_precise,
    parse_timecode,
)


class TestTimecodeHelpers(unittest.TestCase):
    """Vérifie le formatage et l'analyse des timecodes."""

    def test_format_seconds_basic_and_hours(self) -> None:
        self.assertEqual(format_seconds(0), "00:00")
        self.assertEqual(format_seconds(-12.5), "00:00")
        self.assertEqual(format_seconds(65), "01:05")
        self.assertEqual(format_seconds(3661), "01:01:01")

    def test_format_seconds_precise(self) -> None:
        self.assertEqual(format_seconds_precise(135.4), "02:15.4")
        self.assertEqual(format_seconds_precise(135.0), "02:15")
        self.assertEqual(format_seconds_precise(59.99), "01:00")

    def test_parse_timecode_valid_formats(self) -> None:
        self.assertEqual(parse_timecode("0"), 0.0)
        self.assertEqual(parse_timecode("42,5"), 42.5)
        self.assertEqual(parse_timecode("02:15"), 135.0)
        self.assertEqual(parse_timecode("01:02:15.5"), 3735.5)

    def test_parse_timecode_rejects_invalid_values(self) -> None:
        for invalid in ("", "   ", "-5", "nan", "inf", "02:60", "01:60:00", "1:2:3:4", "abc"):
            with self.subTest(raw=invalid):
                with self.assertRaises(ValueError):
                    parse_timecode(invalid)


class TestModels(unittest.TestCase):
    """Vérifie les méthodes utilitaires des entités VideoRun et Marker."""

    def test_display_title_uses_alias_or_fallback(self) -> None:
        run = VideoRun(
            original_filename="2026-11-28 19-27-58.mkv",
            file_path="C:/videos/2026-11-28 19-27-58.mkv",
            virtual_alias="PB 12",
        )
        self.assertEqual(run.display_title(), "PB 12")

        run.virtual_alias = "   "
        self.assertEqual(run.display_title(), "2026-11-28 19-27-58.mkv")

    def test_check_file_exists_without_modifying_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "run.mp4"
            video.write_bytes(b"video-bytes")
            run = VideoRun(
                original_filename=video.name,
                file_path=str(video),
                virtual_alias="Run Test",
            )
            self.assertTrue(run.check_file_exists())
            self.assertEqual(video.read_bytes(), b"video-bytes")

            video.unlink()
            self.assertFalse(run.check_file_exists())

    def test_marker_formatted_timecode(self) -> None:
        marker = Marker(run_id=1, time_seconds=125.0, label="Boss")
        self.assertEqual(marker.formatted_timecode(), "02:05")

    def test_format_iso_datetime_for_display(self) -> None:
        self.assertEqual(format_iso_datetime_for_display(""), "—")
        self.assertEqual(format_iso_datetime_for_display("2026-06-15T14:30:00"), "15/06/2026 14:30")
        self.assertEqual(format_iso_datetime_for_display("invalid-iso"), "invalid-iso")


if __name__ == "__main__":
    unittest.main()
