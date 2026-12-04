"""Panneau fiche de synthèse de run, export JSON/Markdown et sauvegarde SQLite (Incrément 3)."""

from datetime import date
from pathlib import Path
import re
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..models import RunStatus, VideoRun
from ..services import ExportBackupService, RunService


def _safe_filename_stem(title: str) -> str:
    """Transforme un alias virtuel en nom de fichier sûr sous Windows."""
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", title.strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._")
    return cleaned or "run"


class RunSummaryPanelWidget(QFrame):
    """Gère la fiche de synthèse d'une run, les exports et la sauvegarde SQLite."""

    database_restored = Signal()

    def __init__(
        self,
        run_service: RunService,
        export_service: ExportBackupService,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("PanelCard")
        self._run_service = run_service
        self._export_service = export_service
        self._current_run: Optional[VideoRun] = None
        self._is_loading_form = False
        self._is_dirty = False

        self._build_ui()
        self._connect_signals()
        self._set_run_fields_enabled(False)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        title = QLabel("📊  Fiche de synthèse", self)
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self._empty_hint = QLabel(
            "Sélectionnez une run dans la bibliothèque pour éditer sa fiche.", self
        )
        self._empty_hint.setObjectName("EmptyHint")
        self._empty_hint.setWordWrap(True)
        layout.addWidget(self._empty_hint)

        form = QFormLayout()
        form.setSpacing(7)

        self._date_edit = QLineEdit(self)
        self._date_edit.setPlaceholderText("AAAA-MM-JJ")

        self._category_edit = QLineEdit(self)
        self._category_edit.setPlaceholderText("Ex. Any%, Ranked, Montage...")

        self._time_edit = QLineEdit(self)
        self._time_edit.setPlaceholderText("Ex. 19:13.40")

        self._status_combo = QComboBox(self)
        for status in RunStatus:
            self._status_combo.addItem(status.value)
        self._status_combo.setFocusPolicy(Qt.NoFocus)

        self._date_edit.setToolTip("Date de la run (format AAAA-MM-JJ)")
        self._category_edit.setToolTip("Catégorie, mode ou type de run")
        self._time_edit.setToolTip("Temps final, score ou résultat de la run")
        self._status_combo.setToolTip("Statut d'analyse de la run")

        form.addRow("Date :", self._date_edit)
        form.addRow("Catégorie :", self._category_edit)
        form.addRow("Temps / Score :", self._time_edit)
        form.addRow("Statut :", self._status_combo)
        layout.addLayout(form)

        notes_label = QLabel("Notes d'analyse / d'édition :", self)
        layout.addWidget(notes_label)

        self._notes_edit = QPlainTextEdit(self)
        self._notes_edit.setPlaceholderText(
            "Points forts, erreurs à corriger, idées de montage ou de cuts..."
        )
        layout.addWidget(self._notes_edit, stretch=1)

        save_row = QHBoxLayout()
        self._save_btn = QPushButton("💾  Enregistrer la fiche", self)
        self._save_btn.setFocusPolicy(Qt.NoFocus)
        self._save_btn.setToolTip("Enregistrer les modifications de la fiche dans SQLite")
        self._save_status_label = QLabel("", self)
        self._save_status_label.setObjectName("MutedText")
        save_row.addWidget(self._save_btn)
        save_row.addWidget(self._save_status_label, stretch=1)
        layout.addLayout(save_row)

        layout.addWidget(self._divider())

        # Zone Export JSON / Markdown
        export_title = QLabel("📤  Exporter cette run", self)
        export_title.setObjectName("SectionTitle")
        layout.addWidget(export_title)

        export_row = QHBoxLayout()
        self._export_json_btn = QPushButton("{ } JSON...", self)
        self._export_json_btn.setObjectName("SecondaryBtn")
        self._export_json_btn.setToolTip("Exporter la run et ses marqueurs en JSON structuré")
        self._export_md_btn = QPushButton("📝 Markdown...", self)
        self._export_md_btn.setObjectName("SecondaryBtn")
        self._export_md_btn.setToolTip("Exporter la run et ses marqueurs en Markdown lisible")
        for btn in (self._export_json_btn, self._export_md_btn):
            btn.setFocusPolicy(Qt.NoFocus)
        export_row.addWidget(self._export_json_btn)
        export_row.addWidget(self._export_md_btn)
        layout.addLayout(export_row)

        layout.addWidget(self._divider())

        # Zone Sauvegarde / Restauration SQLite (toujours active même si aucune run ouverte)
        backup_title = QLabel("💾  Base de données locale", self)
        backup_title.setObjectName("SectionTitle")
        layout.addWidget(backup_title)

        backup_row = QHBoxLayout()
        self._backup_btn = QPushButton("⬇ Sauvegarder...", self)
        self._backup_btn.setObjectName("SecondaryBtn")
        self._backup_btn.setToolTip("Créer une copie de sauvegarde de la base SQLite locale")
        self._restore_btn = QPushButton("⬆ Restaurer...", self)
        self._restore_btn.setObjectName("WarningBtn")
        self._restore_btn.setToolTip("Restaurer une sauvegarde SQLite (les vidéos disque restent intactes)")
        for btn in (self._backup_btn, self._restore_btn):
            btn.setFocusPolicy(Qt.NoFocus)
        backup_row.addWidget(self._backup_btn)
        backup_row.addWidget(self._restore_btn)
        layout.addLayout(backup_row)

    @staticmethod
    def _divider() -> QFrame:
        divider = QFrame()
        divider.setObjectName("Divider")
        divider.setFixedHeight(1)
        return divider

    def _connect_signals(self) -> None:
        self._date_edit.textChanged.connect(self._mark_dirty)
        self._category_edit.textChanged.connect(self._mark_dirty)
        self._time_edit.textChanged.connect(self._mark_dirty)
        self._status_combo.currentTextChanged.connect(self._mark_dirty)
        self._notes_edit.textChanged.connect(self._mark_dirty)

        self._save_btn.clicked.connect(self.save_summary)
        self._export_json_btn.clicked.connect(lambda: self._export_run("json"))
        self._export_md_btn.clicked.connect(lambda: self._export_run("markdown"))
        self._backup_btn.clicked.connect(self._on_backup_clicked)
        self._restore_btn.clicked.connect(self._on_restore_clicked)

    def _set_run_fields_enabled(self, enabled: bool) -> None:
        for widget in (
            self._date_edit,
            self._category_edit,
            self._time_edit,
            self._status_combo,
            self._notes_edit,
            self._save_btn,
            self._export_json_btn,
            self._export_md_btn,
        ):
            widget.setEnabled(enabled)

    def _mark_dirty(self) -> None:
        if self._is_loading_form or self._current_run is None:
            return
        self._is_dirty = True
        self._save_status_label.setText("Modifications non enregistrées")

    def set_run(self, run: Optional[VideoRun]) -> None:
        """Sauvegarde d'éventuelles notes en cours puis affiche la fiche de la run sélectionnée."""
        if self._current_run is not None and (run is None or self._current_run.id != run.id):
            self.save_if_dirty()

        self._current_run = run
        self._is_loading_form = True
        try:
            self._empty_hint.setVisible(run is None or run.id is None)
            if run is None or run.id is None:
                self._date_edit.clear()
                self._category_edit.clear()
                self._time_edit.clear()
                self._status_combo.setCurrentText(RunStatus.A_ANALYSER.value)
                self._notes_edit.clear()
                self._save_status_label.setText("")
                self._set_run_fields_enabled(False)
            else:
                self._date_edit.setText(run.run_date)
                self._category_edit.setText(run.category)
                self._time_edit.setText(run.run_time)
                idx = self._status_combo.findText(run.status)
                self._status_combo.setCurrentIndex(idx if idx >= 0 else 0)
                self._notes_edit.setPlainText(run.notes)
                self._save_status_label.setText("Fiche à jour")
                self._set_run_fields_enabled(True)
            self._is_dirty = False
        finally:
            self._is_loading_form = False

    def discard_changes(self) -> None:
        """Abandonne l'état modifié sans écrire (avant suppression ou restauration)."""
        self._is_dirty = False
        self._save_status_label.clear()

    def save_if_dirty(self) -> None:
        """Enregistre silencieusement si l'utilisateur a modifié des champs sans cliquer."""
        if self._is_dirty and self._current_run is not None:
            self.save_summary()

    def save_summary(self) -> None:
        """Enregistre la fiche courante dans SQLite."""
        if self._current_run is None or self._current_run.id is None:
            return
        try:
            updated = self._run_service.save_run_summary(
                run_id=self._current_run.id,
                run_date=self._date_edit.text(),
                category=self._category_edit.text(),
                run_time=self._time_edit.text(),
                status=self._status_combo.currentText(),
                notes=self._notes_edit.toPlainText(),
            )
        except (ValueError, LookupError) as exc:
            QMessageBox.warning(self, "Enregistrement impossible", str(exc))
            return

        self._current_run.run_date = updated.run_date
        self._current_run.category = updated.category
        self._current_run.run_time = updated.run_time
        self._current_run.status = updated.status
        self._current_run.notes = updated.notes
        self._is_dirty = False
        self._save_status_label.setText("Enregistrée dans SQLite")

    def _export_run(self, fmt: str) -> None:
        if self._current_run is None or self._current_run.id is None:
            return
        self.save_if_dirty()

        stem = _safe_filename_stem(self._current_run.display_title())
        if fmt == "json":
            default_name = f"{stem}_cutsheet.json"
            file_filter = "Fichier JSON (*.json)"
            title = "Exporter la run en JSON"
        else:
            default_name = f"{stem}_cutsheet.md"
            file_filter = "Document Markdown (*.md)"
            title = "Exporter la run en Markdown"

        default_path = str(Path.home() / "Documents" / default_name)
        chosen_path, _ = QFileDialog.getSaveFileName(self, title, default_path, file_filter)
        if not chosen_path:
            return

        try:
            if fmt == "json":
                out = self._export_service.export_json(self._current_run.id, chosen_path)
            else:
                out = self._export_service.export_markdown(self._current_run.id, chosen_path)
        except (OSError, LookupError) as exc:
            QMessageBox.warning(self, "Export impossible", str(exc))
            return

        QMessageBox.information(
            self,
            "Export réussi",
            f"Fichier exporté avec succès :\n{out}",
        )

    def _on_backup_clicked(self) -> None:
        default_name = f"runnote_backup_{date.today().isoformat()}.db"
        default_path = str(Path.home() / "Documents" / default_name)
        chosen_path, _ = QFileDialog.getSaveFileName(
            self,
            "Sauvegarder la base de données SQLite",
            default_path,
            "Base SQLite (*.db)",
        )
        if not chosen_path:
            return

        self.save_if_dirty()
        try:
            dest = self._export_service.backup_database(chosen_path)
        except OSError as exc:
            QMessageBox.warning(self, "Sauvegarde impossible", str(exc))
            return

        QMessageBox.information(
            self,
            "Sauvegarde créée",
            f"Base de données sauvegardée sans aucune vidéo binaire :\n{dest}",
        )

    def _on_restore_clicked(self) -> None:
        chosen_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choisir une sauvegarde SQLite à restaurer",
            str(Path.home() / "Documents"),
            "Base SQLite (*.db);;Tous les fichiers (*.*)",
        )
        if not chosen_path:
            return

        reply = QMessageBox.question(
            self,
            "Confirmer la restauration",
            "Restaurer cette sauvegarde remplacera vos notes, alias et marqueurs actuels "
            "par ceux du fichier sélectionné.\n\n"
            "Vos fichiers vidéo sur le disque ne seront jamais modifiés.\n"
            "Continuer ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            self._export_service.restore_database(chosen_path)
        except (FileNotFoundError, ValueError, OSError) as exc:
            QMessageBox.warning(self, "Restauration impossible", str(exc))
            return

        self._current_run = None
        self._is_dirty = False
        self.database_restored.emit()
        QMessageBox.information(
            self,
            "Restauration réussie",
            "La base de données a été restaurée avec succès.",
        )
