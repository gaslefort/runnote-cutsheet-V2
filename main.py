"""Point d'entrée de l'application locale RunNote & CutSheet (V2)."""

from pathlib import Path
import sys

from PySide6.QtWidgets import QApplication

# Permet d'importer le package src/runnote directement sans configurer PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runnote.database import SQLiteRepository  # noqa: E402
from runnote.services import ExportBackupService, MarkerService, RunService  # noqa: E402
from runnote.ui.icon import build_app_icon  # noqa: E402
from runnote.ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    """Initialise la base SQLite locale, les services et la fenêtre principale."""
    db_path = PROJECT_ROOT / "data" / "runnote.db"
    repo = SQLiteRepository(db_path)
    run_service = RunService(repo)
    marker_service = MarkerService(repo)
    export_service = ExportBackupService(repo)

    app = QApplication(sys.argv)
    app.setApplicationName("RunNote & CutSheet V2")
    app.setWindowIcon(build_app_icon())

    window = MainWindow(run_service, marker_service, export_service)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
