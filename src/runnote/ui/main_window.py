"""Fenêtre principale PySide6 de RunNote & CutSheet (V2 — Incrément 1)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QCloseEvent, QColor
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..models import VideoRun
from ..services import RunService
from .player_widget import VideoPlayerWidget


VIDEO_FILE_FILTER = (
    "Fichiers vidéo (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.flv *.wmv *.ts);;"
    "Tous les fichiers (*.*)"
)

APP_STYLESHEET = """
QMainWindow {
    background-color: #111827;
    color: #F3F4F6;
}
QWidget {
    color: #E5E7EB;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#PanelCard {
    background-color: #1F2937;
    border: 1px solid #374151;
    border-radius: 8px;
}
QFrame#AlertBanner {
    background-color: #7F1D1D;
    border: 1px solid #EF4444;
    border-radius: 6px;
}
QLabel#SectionTitle {
    font-size: 15px;
    font-weight: bold;
    color: #93C5FD;
}
QLabel#MutedText {
    color: #9CA3AF;
    font-size: 12px;
}
QListWidget {
    background-color: #111827;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 4px;
}
QListWidget::item {
    padding: 7px 8px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}
QPushButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 7px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1D4ED8;
}
QPushButton:disabled {
    background-color: #374151;
    color: #6B7280;
}
QPushButton#SecondaryBtn {
    background-color: #374151;
}
QPushButton#SecondaryBtn:hover {
    background-color: #4B5563;
}
QPushButton#DangerBtn {
    background-color: #991B1B;
}
QPushButton#DangerBtn:hover {
    background-color: #B91C1C;
}
QPushButton#WarningBtn {
    background-color: #D97706;
}
QPushButton#WarningBtn:hover {
    background-color: #B45309;
}
QSlider:focus {
    border: 1px solid #60A5FA;
    border-radius: 4px;
    background-color: #1E293B;
}
"""


class MainWindow(QMainWindow):
    """Fenêtre principale coordonnant bibliothèque locale, lecteur et services."""

    def __init__(self, run_service: RunService) -> None:
        super().__init__()
        self.run_service = run_service
        self._current_run: Optional[VideoRun] = None
        self._runs_by_id: dict[int, VideoRun] = {}

        self.setWindowTitle("RunNote & CutSheet (V2) — Application locale")
        self.resize(1240, 740)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_ui()
        self._connect_signals()
        self.refresh_runs_list()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Intercepte Espace pour Lire/Pause sauf lors de la saisie dans un champ texte."""
        if event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space:
            if self.isActiveWindow() and not event.isAutoRepeat():
                focus = QApplication.focusWidget()
                if not isinstance(
                    focus, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)
                ):
                    self._player_widget.toggle_play_pause()
                    return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Nettoie le filtre d'événements global et arrête le lecteur à la fermeture."""
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._player_widget.clear_video()
        super().closeEvent(event)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 12, 12, 12)

        splitter = QSplitter(Qt.Horizontal, self)
        root_layout.addWidget(splitter)

        splitter.addWidget(self._build_library_panel())
        splitter.addWidget(self._build_player_panel())
        splitter.addWidget(self._build_next_step_panel())
        splitter.setSizes([290, 640, 300])

    def _build_library_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("PanelCard")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("Bibliothèque des runs", panel)
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self._import_btn = QPushButton("+ Importer une vidéo", panel)
        layout.addWidget(self._import_btn)

        self._runs_list = QListWidget(panel)
        layout.addWidget(self._runs_list, stretch=1)

        actions_row1 = QHBoxLayout()
        self._rename_btn = QPushButton("Renommer (alias)", panel)
        self._rename_btn.setObjectName("SecondaryBtn")
        self._relocate_btn = QPushButton("Relocaliser", panel)
        self._relocate_btn.setObjectName("WarningBtn")
        actions_row1.addWidget(self._rename_btn)
        actions_row1.addWidget(self._relocate_btn)
        layout.addLayout(actions_row1)

        actions_row2 = QHBoxLayout()
        self._refresh_btn = QPushButton("Vérifier fichiers", panel)
        self._refresh_btn.setObjectName("SecondaryBtn")
        self._remove_btn = QPushButton("Retirer de l'app", panel)
        self._remove_btn.setObjectName("DangerBtn")
        actions_row2.addWidget(self._refresh_btn)
        actions_row2.addWidget(self._remove_btn)
        layout.addLayout(actions_row2)

        for btn in (
            self._import_btn,
            self._rename_btn,
            self._relocate_btn,
            self._refresh_btn,
            self._remove_btn,
        ):
            btn.setFocusPolicy(Qt.NoFocus)

        self._set_run_actions_enabled(False)
        return panel

    def _build_player_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("PanelCard")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        header_row = QHBoxLayout()
        self._selected_title_label = QLabel("Aucune vidéo sélectionnée", panel)
        self._selected_title_label.setObjectName("SectionTitle")
        header_row.addWidget(self._selected_title_label, stretch=1)
        layout.addLayout(header_row)

        # Bannière d'alerte si le fichier disque a été déplacé ou supprimé
        self._missing_banner = QFrame(panel)
        self._missing_banner.setObjectName("AlertBanner")
        banner_layout = QHBoxLayout(self._missing_banner)
        banner_layout.setContentsMargins(10, 8, 10, 8)
        self._missing_text = QLabel(
            "Fichier vidéo introuvable sur le disque. L'alias et les notes sont conservés.",
            self._missing_banner,
        )
        self._missing_text.setWordWrap(True)
        self._banner_relocate_btn = QPushButton("Relocaliser le fichier...", self._missing_banner)
        self._banner_relocate_btn.setObjectName("WarningBtn")
        self._banner_relocate_btn.setFocusPolicy(Qt.NoFocus)
        banner_layout.addWidget(self._missing_text, stretch=1)
        banner_layout.addWidget(self._banner_relocate_btn)
        self._missing_banner.setVisible(False)
        layout.addWidget(self._missing_banner)

        self._player_widget = VideoPlayerWidget(panel)
        layout.addWidget(self._player_widget, stretch=1)

        # Métadonnées d'origine (montre que le fichier disque n'est jamais modifié)
        meta_frame = QFrame(panel)
        meta_frame.setStyleSheet(
            "background-color: #111827; border: 1px solid #374151; border-radius: 6px;"
        )
        meta_layout = QVBoxLayout(meta_frame)
        meta_layout.setContentsMargins(10, 8, 10, 8)
        meta_layout.setSpacing(3)

        self._orig_name_label = QLabel("Fichier d'origine sur disque : —", meta_frame)
        self._orig_name_label.setObjectName("MutedText")
        self._orig_path_label = QLabel("Chemin complet : —", meta_frame)
        self._orig_path_label.setObjectName("MutedText")
        self._orig_path_label.setWordWrap(True)

        meta_layout.addWidget(self._orig_name_label)
        meta_layout.addWidget(self._orig_path_label)
        layout.addWidget(meta_frame)

        return panel

    def _build_next_step_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("PanelCard")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("Marqueurs & Fiche de run", panel)
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        info = QLabel(
            "Socle V2 (Incrément 1) actif :\n"
            "• Chargement local sans modifier les originaux\n"
            "• Alias virtuel enregistré dans SQLite\n"
            "• Détection & relocalisation de fichiers déplacés\n\n"
            "À l'étape suivante (Incrément 2 & 3), cette zone accueillera :\n"
            "• Les marqueurs temporels interactifs (Split, Reset, Clip, Effet)\n"
            "• Le saut immédiat au clic sur un marqueur\n"
            "• La fiche de synthèse et l'export JSON / Markdown.",
            panel,
        )
        info.setWordWrap(True)
        info.setObjectName("MutedText")
        layout.addWidget(info)
        layout.addStretch(1)
        return panel

    def _connect_signals(self) -> None:
        self._import_btn.clicked.connect(self._on_import_clicked)
        self._rename_btn.clicked.connect(self._on_rename_clicked)
        self._relocate_btn.clicked.connect(self._on_relocate_clicked)
        self._banner_relocate_btn.clicked.connect(self._on_relocate_clicked)
        self._refresh_btn.clicked.connect(lambda: self.refresh_runs_list())
        self._remove_btn.clicked.connect(self._on_remove_clicked)
        self._runs_list.currentItemChanged.connect(self._on_run_selected)
        self._player_widget.playback_error.connect(self._on_playback_error)

    def _set_run_actions_enabled(self, enabled: bool) -> None:
        for btn in (self._rename_btn, self._relocate_btn, self._remove_btn):
            btn.setEnabled(enabled)

    def refresh_runs_list(
        self, select_run_id: Optional[int] = None, force_reload: bool = False
    ) -> None:
        """Recharge la liste depuis SQLite et vérifie l'existence de chaque fichier."""
        target_id = select_run_id or (self._current_run.id if self._current_run else None)
        runs = self.run_service.list_runs()
        self._runs_by_id = {r.id: r for r in runs if r.id is not None}

        self._runs_list.blockSignals(True)
        self._runs_list.clear()
        selected_row = -1
        for idx, run in enumerate(runs):
            prefix = "[OK]" if run.is_available else "[Introuvable]"
            item = QListWidgetItem(f"{prefix} {run.display_title()}")
            item.setData(Qt.UserRole, run.id)
            if not run.is_available:
                item.setForeground(QColor("#FCA5A5"))
            self._runs_list.addItem(item)
            if target_id is not None and run.id == target_id:
                selected_row = idx
        self._runs_list.blockSignals(False)

        if selected_row >= 0 and target_id is not None:
            self._runs_list.blockSignals(True)
            self._runs_list.setCurrentRow(selected_row)
            self._runs_list.blockSignals(False)
            self._load_selected_run(self._runs_by_id[target_id], force_reload=force_reload)
        elif runs:
            self._runs_list.blockSignals(True)
            self._runs_list.setCurrentRow(0)
            self._runs_list.blockSignals(False)
            self._load_selected_run(runs[0], force_reload=force_reload)
        else:
            self._clear_selection()

    def _clear_selection(self) -> None:
        self._current_run = None
        self._set_run_actions_enabled(False)
        self._selected_title_label.setText("Aucune vidéo sélectionnée")
        self._orig_name_label.setText("Fichier d'origine sur disque : —")
        self._orig_path_label.setText("Chemin complet : —")
        self._missing_banner.setVisible(False)
        self._player_widget.clear_video()

    def _on_run_selected(
        self,
        current: Optional[QListWidgetItem],
        _previous: Optional[QListWidgetItem],
    ) -> None:
        if current is None:
            self._clear_selection()
            return
        run_id = current.data(Qt.UserRole)
        run = self._runs_by_id.get(run_id)
        if run is None:
            self._clear_selection()
            return
        self._load_selected_run(run)

    def _load_selected_run(self, run: VideoRun, force_reload: bool = False) -> None:
        self._current_run = run
        self._set_run_actions_enabled(True)
        available = self.run_service.verify_availability(run)

        self._selected_title_label.setText(run.display_title())
        self._orig_name_label.setText(
            f"Fichier d'origine sur disque (inchangé) : {run.original_filename}"
        )
        self._orig_path_label.setText(f"Chemin complet : {run.file_path}")

        if available:
            self._missing_banner.setVisible(False)
            self._player_widget.load_video(run.file_path, force_reload=force_reload)
        else:
            self._missing_banner.setVisible(True)
            self._player_widget.clear_video()

    def _on_import_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Sélectionner une vidéo locale",
            "",
            VIDEO_FILE_FILTER,
        )
        if not file_path:
            return

        default_alias = Path(file_path).stem
        alias, accepted = QInputDialog.getText(
            self,
            "Alias virtuel (affichage uniquement)",
            "Nom lisible dans l'application (le fichier sur le disque ne sera pas renommé) :",
            text=default_alias,
        )
        if not accepted:
            return

        try:
            created = self.run_service.import_video(file_path, alias)
        except (FileNotFoundError, ValueError) as exc:
            QMessageBox.warning(self, "Import impossible", str(exc))
            return

        self.refresh_runs_list(select_run_id=created.id)

    def _on_rename_clicked(self) -> None:
        if self._current_run is None or self._current_run.id is None:
            return

        new_alias, accepted = QInputDialog.getText(
            self,
            "Renommage virtuel",
            "Nouvel alias virtuel (le fichier d'origine sur disque reste intact) :",
            text=self._current_run.display_title(),
        )
        if not accepted:
            return

        try:
            updated = self.run_service.rename_virtually(self._current_run.id, new_alias)
        except (ValueError, LookupError) as exc:
            QMessageBox.warning(self, "Renommage impossible", str(exc))
            return

        self.refresh_runs_list(select_run_id=updated.id)

    def _on_relocate_clicked(self) -> None:
        if self._current_run is None or self._current_run.id is None:
            return

        new_path, _ = QFileDialog.getOpenFileName(
            self,
            f"Retrouver le fichier pour « {self._current_run.display_title()} »",
            "",
            VIDEO_FILE_FILTER,
        )
        if not new_path:
            return

        try:
            updated = self.run_service.relocate_video(self._current_run.id, new_path)
        except (FileNotFoundError, ValueError, LookupError) as exc:
            QMessageBox.warning(self, "Relocalisation impossible", str(exc))
            return

        QMessageBox.information(
            self,
            "Fichier relocalisé",
            "Le nouveau chemin a été enregistré.\n"
            "L'alias virtuel, les marqueurs et les notes ont été conservés.",
        )
        self.refresh_runs_list(select_run_id=updated.id, force_reload=True)

    def _on_remove_clicked(self) -> None:
        if self._current_run is None or self._current_run.id is None:
            return

        reply = QMessageBox.question(
            self,
            "Retirer de la bibliothèque",
            f"Retirer « {self._current_run.display_title()} » de RunNote & CutSheet ?\n\n"
            "Attention : cela supprime ses notes/marqueurs de l'application, "
            "mais ne supprime JAMAIS votre vidéo du disque dur.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        self.run_service.remove_from_library(self._current_run.id)
        self._current_run = None
        self.refresh_runs_list()

    def _on_playback_error(self, message: str) -> None:
        QMessageBox.warning(self, "Erreur de lecture vidéo", message)
