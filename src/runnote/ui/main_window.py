"""Fenêtre principale PySide6 de RunNote & CutSheet (V2 — Incrément 1)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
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
    QScrollArea,
    QSlider,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..models import VideoRun
from ..services import ExportBackupService, MarkerService, RunService
from .delegates import RUN_OBJECT_ROLE, RunItemDelegate
from .marker_panel import MarkerPanelWidget
from .player_widget import VideoPlayerWidget
from .summary_panel import RunSummaryPanelWidget


VIDEO_FILE_FILTER = (
    "Fichiers vidéo (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.flv *.wmv *.ts);;"
    "Tous les fichiers (*.*)"
)

APP_STYLESHEET = """
/* ── Base ── */
QMainWindow {
    background-color: #0D1117;
    color: #E6EDF3;
}
QWidget {
    color: #E6EDF3;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}

/* ── Panneaux (cards) ── */
QFrame#PanelCard {
    background-color: #161B22;
    border: 1px solid #30363D;
    border-radius: 8px;
}
QFrame#AlertBanner {
    background-color: #2D1418;
    border: 1px solid #F85149;
    border-radius: 6px;
}
QFrame#TopBar {
    background-color: #161B22;
    border: 1px solid #30363D;
    border-radius: 8px;
}
QFrame#MetaFrame {
    background-color: #0D1117;
    border: 1px solid #21262D;
    border-radius: 6px;
}
QFrame#DetailFrame {
    background-color: #0D1117;
    border: 1px solid #21262D;
    border-radius: 6px;
}
QFrame#Divider {
    background-color: #21262D;
    border: none;
}
QFrame#EmptyState {
    background-color: transparent;
    border: none;
}
QScrollArea#SummaryScroll {
    background-color: transparent;
    border: none;
}
QScrollArea#SummaryScroll > QWidget {
    background-color: transparent;
}

/* ── Titres et texte secondaire ── */
QLabel#SectionTitle {
    font-size: 14px;
    font-weight: 600;
    color: #C9D1D9;
}
QLabel#AppTitle {
    font-size: 16px;
    font-weight: 600;
    color: #F0F6FC;
}
QLabel#AppSubtitle {
    color: #8B949E;
    font-size: 12px;
}
QLabel#MutedText {
    color: #8B949E;
    font-size: 12px;
}
QLabel#LocalPill {
    background-color: #12261A;
    color: #3FB950;
    border: 1px solid #238636;
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#VersionPill {
    background-color: #21262D;
    color: #8B949E;
    border: 1px solid #30363D;
    border-radius: 9px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#CountPill {
    background-color: #21262D;
    color: #8B949E;
    border: 1px solid #30363D;
    border-radius: 9px;
    padding: 1px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#EmptyTitle {
    color: #C9D1D9;
    font-size: 14px;
    font-weight: 600;
}
QLabel#EmptyHint {
    color: #6E7681;
    font-size: 12px;
}

/* ── Liste de la bibliothèque ── */
QListWidget {
    background-color: #0D1117;
    border: 1px solid #30363D;
    border-radius: 6px;
    padding: 4px;
    outline: none;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 5px;
    margin: 1px 0;
}
QListWidget::item:hover {
    background-color: #1B222C;
}
QListWidget::item:selected {
    background-color: #1B2A3A;
    color: #F0F6FC;
}

/* ── Boutons ── */
QPushButton {
    background-color: #1F6FEB;
    color: #FFFFFF;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #2F81F7;
}
QPushButton:pressed {
    background-color: #1A5FCC;
}
QPushButton:disabled {
    background-color: #21262D;
    color: #484F58;
    border-color: #30363D;
}
QPushButton#PlayBtn {
    background-color: #238636;
    padding: 7px 18px;
}
QPushButton#PlayBtn:hover {
    background-color: #2EA043;
}
QPushButton#PlayBtn:pressed {
    background-color: #1A7F37;
}
QPushButton#SecondaryBtn {
    background-color: #21262D;
    color: #C9D1D9;
    border: 1px solid #30363D;
}
QPushButton#SecondaryBtn:hover {
    background-color: #30363D;
}
QPushButton#DangerBtn {
    background-color: #B62324;
}
QPushButton#DangerBtn:hover {
    background-color: #DA3633;
}
QPushButton#DangerBtn:pressed {
    background-color: #8E1E1F;
}
QPushButton#WarningBtn {
    background-color: #2D2416;
    color: #E3B341;
    border: 1px solid #9E6A03;
}
QPushButton#WarningBtn:hover {
    background-color: #3D301C;
}
QPushButton#WarningBtn:pressed {
    background-color: #211A10;
}
QPushButton#PlayBtn:disabled,
QPushButton#SecondaryBtn:disabled,
QPushButton#DangerBtn:disabled,
QPushButton#WarningBtn:disabled {
    background-color: #21262D;
    color: #484F58;
    border-color: #30363D;
}

/* ── Sliders (timeline + volume) ── */
QSlider::groove:horizontal {
    height: 6px;
    background: #30363D;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #2F81F7;
    border: 2px solid #1F6FEB;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #58A6FF;
}
QSlider::sub-page:horizontal {
    background: #1F6FEB;
    border-radius: 3px;
}
QSlider#TimelineSlider::groove:horizontal {
    height: 8px;
    border-radius: 4px;
}
QSlider#TimelineSlider::handle:horizontal {
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 9px;
}
QSlider:focus {
    border: 1px solid #2F81F7;
    border-radius: 4px;
    background-color: transparent;
}

/* ── Champs de saisie ── */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {
    background-color: #0D1117;
    color: #E6EDF3;
    border: 1px solid #30363D;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #1F6FEB;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid #2F81F7;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QTextEdit:disabled, QComboBox:disabled {
    background-color: #0D1117;
    color: #484F58;
    border-color: #21262D;
}
QComboBox QAbstractItemView {
    background-color: #161B22;
    color: #E6EDF3;
    selection-background-color: #1F6FEB;
    border: 1px solid #30363D;
    border-radius: 4px;
}
QComboBox::drop-down {
    border: none;
    padding-right: 6px;
}

/* ── Onglets ── */
QTabWidget::pane {
    border: none;
}
QTabBar::tab {
    background-color: transparent;
    color: #8B949E;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 9px 14px;
    margin-right: 4px;
    font-weight: 600;
}
QTabBar::tab:hover {
    color: #E6EDF3;
    background-color: #161B22;
}
QTabBar::tab:selected {
    background-color: transparent;
    color: #F0F6FC;
    border-bottom: 2px solid #2F81F7;
}

/* ── Dialogue ── */
QDialog {
    background-color: #161B22;
}

/* ── Barre d'état ── */
QStatusBar {
    background-color: #0D1117;
    color: #8B949E;
    font-size: 12px;
    border-top: 1px solid #21262D;
}
QStatusBar::item {
    border: none;
}

/* ── Séparateurs et info-bulles ── */
QSplitter::handle {
    background-color: transparent;
    width: 8px;
}
QToolTip {
    background-color: #161B22;
    color: #E6EDF3;
    border: 1px solid #30363D;
    padding: 5px 8px;
    border-radius: 4px;
}

/* ── Scrollbars ── */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #30363D;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #484F58;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #30363D;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover {
    background: #484F58;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
"""


class MainWindow(QMainWindow):
    """Fenêtre principale coordonnant bibliothèque locale, lecteur et services."""

    def __init__(
        self,
        run_service: RunService,
        marker_service: Optional[MarkerService] = None,
        export_service: Optional[ExportBackupService] = None,
    ) -> None:
        super().__init__()
        self.run_service = run_service
        self.marker_service = marker_service or MarkerService(run_service.repo)
        self.export_service = export_service or ExportBackupService(run_service.repo)
        self._current_run: Optional[VideoRun] = None
        self._runs_by_id: dict[int, VideoRun] = {}

        self.setWindowTitle("RunNote & CutSheet V2 — Analyse locale de runs")
        self.resize(1280, 780)
        self.setMinimumSize(1080, 680)
        self.setStyleSheet(APP_STYLESHEET)

        self._build_ui()
        self._connect_signals()
        self.refresh_runs_list()

        # Sauvegarde périodique de la position toutes les 5 s pendant la lecture
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(5000)
        self._autosave_timer.timeout.connect(self._on_autosave_tick)
        self._autosave_timer.start()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Intercepte Espace (Lire/Pause), F/Échap (Plein écran), flèches et M (marqueur)."""
        if event.type() == QEvent.KeyPress and not event.isAutoRepeat():
            in_player_context = self.isActiveWindow() or self._player_widget.is_fullscreen()
            if in_player_context:
                focus = QApplication.focusWidget()
                is_text_input = isinstance(
                    focus, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)
                )
                if event.key() == Qt.Key_Space and not is_text_input:
                    self._player_widget.toggle_play_pause()
                    return True
                if event.key() == Qt.Key_F and not is_text_input:
                    self._player_widget.toggle_fullscreen()
                    return True
                if event.key() == Qt.Key_Escape and self._player_widget.is_fullscreen():
                    self._player_widget.exit_fullscreen()
                    return True
                if (
                    event.key() in (Qt.Key_Left, Qt.Key_Right)
                    and not is_text_input
                    and not isinstance(focus, QSlider)
                ):
                    delta = -5.0 if event.key() == Qt.Key_Left else 5.0
                    self._player_widget.step_seconds(delta)
                    return True
                if (
                    event.key() == Qt.Key_M
                    and not is_text_input
                    and not self._player_widget.is_fullscreen()
                ):
                    self._on_quick_add_marker()
                    return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Sauvegarde position et fiche, nettoie les filtres et ferme proprement le lecteur."""
        self._autosave_timer.stop()
        self._save_current_position()
        self._summary_panel.save_if_dirty()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._player_widget.exit_fullscreen()
        self._player_widget.clear_video()
        super().closeEvent(event)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(10)

        root_layout.addWidget(self._build_top_bar())

        splitter = QSplitter(Qt.Horizontal, self)
        splitter.setChildrenCollapsible(False)
        root_layout.addWidget(splitter, stretch=1)

        splitter.addWidget(self._build_library_panel())
        splitter.addWidget(self._build_player_panel())

        self._right_tabs = QTabWidget(self)
        self._right_tabs.setFocusPolicy(Qt.NoFocus)
        self._right_tabs.setDocumentMode(True)
        self._marker_panel = MarkerPanelWidget(
            self.marker_service,
            get_current_time_cb=self._player_widget.current_time_seconds,
            parent=self._right_tabs,
        )
        self._summary_panel = RunSummaryPanelWidget(
            self.run_service,
            self.export_service,
            parent=self._right_tabs,
        )
        self._summary_panel.setMinimumHeight(640)
        self._summary_scroll = QScrollArea(self._right_tabs)
        self._summary_scroll.setObjectName("SummaryScroll")
        self._summary_scroll.setWidgetResizable(True)
        self._summary_scroll.setFrameShape(QFrame.NoFrame)
        self._summary_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._summary_scroll.setWidget(self._summary_panel)

        self._right_tabs.addTab(self._marker_panel, "Marqueurs")
        self._right_tabs.addTab(self._summary_scroll, "Fiche && Export")

        splitter.addWidget(self._right_tabs)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([280, 610, 390])

        # Barre d'état en bas de la fenêtre
        self._app_status_bar = QStatusBar(self)
        self.setStatusBar(self._app_status_bar)
        self._status_runs_label = QLabel("", self._app_status_bar)
        self._status_shortcut_label = QLabel(
            "Espace : Lire/Pause  ·  F : Plein écran  ·  M : Marqueur rapide",
            self._app_status_bar,
        )
        self._status_shortcut_label.setStyleSheet("color: #64748B; font-size: 11px;")
        self._app_status_bar.addWidget(self._status_runs_label, stretch=1)
        self._app_status_bar.addPermanentWidget(self._status_shortcut_label)

    def _build_top_bar(self) -> QFrame:
        bar = QFrame(self)
        bar.setObjectName("TopBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(10)

        title = QLabel("RunNote & CutSheet", bar)
        title.setObjectName("AppTitle")
        version = QLabel("V2", bar)
        version.setObjectName("VersionPill")
        subtitle = QLabel("Analyse de runs et cuts", bar)
        subtitle.setObjectName("AppSubtitle")

        layout.addWidget(title)
        layout.addWidget(version)
        layout.addWidget(subtitle)
        layout.addStretch(1)

        local_badge = QLabel("Base locale", bar)
        local_badge.setObjectName("LocalPill")
        layout.addWidget(local_badge)
        return bar

    def _build_library_panel(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("PanelCard")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        title = QLabel("Bibliothèque des runs", panel)
        title.setObjectName("SectionTitle")
        self._library_count_label = QLabel("0 run", panel)
        self._library_count_label.setObjectName("CountPill")
        self._library_count_label.setToolTip("Nombre de runs enregistrées")
        header_row.addWidget(title, stretch=1)
        header_row.addWidget(self._library_count_label)
        layout.addLayout(header_row)

        self._import_btn = QPushButton("+  Importer une vidéo", panel)
        self._import_btn.setToolTip(
            "Référencer une vidéo locale sans la copier ni la modifier sur le disque"
        )
        layout.addWidget(self._import_btn)

        self._runs_list = QListWidget(panel)
        self._runs_list.setItemDelegate(RunItemDelegate(self._runs_list))
        self._runs_list.setUniformItemSizes(True)
        self._runs_list.setMouseTracking(True)
        self._runs_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._runs_list.setAccessibleName("Bibliothèque des runs")
        self._runs_list.setToolTip("Double-clic : renommer l'alias d'affichage")

        self._empty_library_widget = QFrame(panel)
        self._empty_library_widget.setObjectName("EmptyState")
        empty_layout = QVBoxLayout(self._empty_library_widget)
        empty_layout.setContentsMargins(18, 18, 18, 18)
        empty_layout.setSpacing(6)
        empty_title = QLabel("Aucune vidéo dans la bibliothèque", self._empty_library_widget)
        empty_title.setObjectName("EmptyTitle")
        empty_title.setAlignment(Qt.AlignCenter)
        empty_hint = QLabel(
            "Importez un fichier vidéo pour commencer à annoter vos runs.",
            self._empty_library_widget,
        )
        empty_hint.setObjectName("EmptyHint")
        empty_hint.setAlignment(Qt.AlignCenter)
        empty_hint.setWordWrap(True)
        empty_layout.addStretch(1)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        empty_layout.addStretch(1)

        self._library_stack = QStackedWidget(panel)
        self._library_stack.addWidget(self._runs_list)
        self._library_stack.addWidget(self._empty_library_widget)
        layout.addWidget(self._library_stack, stretch=1)

        actions_row1 = QHBoxLayout()
        self._rename_btn = QPushButton("Renommer", panel)
        self._rename_btn.setObjectName("SecondaryBtn")
        self._rename_btn.setToolTip("Modifier l'alias d'affichage (le fichier disque reste intact)")
        self._relocate_btn = QPushButton("Relocaliser", panel)
        self._relocate_btn.setObjectName("WarningBtn")
        self._relocate_btn.setToolTip("Réassocier la run à un fichier vidéo déplacé")
        actions_row1.addWidget(self._rename_btn)
        actions_row1.addWidget(self._relocate_btn)
        layout.addLayout(actions_row1)

        actions_row2 = QHBoxLayout()
        self._refresh_btn = QPushButton("Vérifier", panel)
        self._refresh_btn.setObjectName("SecondaryBtn")
        self._refresh_btn.setToolTip("Vérifier la présence des fichiers vidéo sur le disque")
        self._remove_btn = QPushButton("Retirer", panel)
        self._remove_btn.setObjectName("DangerBtn")
        self._remove_btn.setToolTip(
            "Retirer la run de la bibliothèque (la vidéo reste toujours sur le disque)"
        )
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
        meta_frame.setObjectName("MetaFrame")
        meta_layout = QVBoxLayout(meta_frame)
        meta_layout.setContentsMargins(10, 8, 10, 8)
        meta_layout.setSpacing(3)

        self._orig_name_label = QLabel("Fichier d'origine sur disque : —", meta_frame)
        self._orig_name_label.setObjectName("MutedText")
        self._orig_path_label = QLabel("Chemin complet : —", meta_frame)
        self._orig_path_label.setObjectName("MutedText")
        self._orig_path_label.setWordWrap(True)
        self._last_pos_label = QLabel("Dernière position mémorisée : —", meta_frame)
        self._last_pos_label.setObjectName("MutedText")

        meta_layout.addWidget(self._orig_name_label)
        meta_layout.addWidget(self._orig_path_label)
        meta_layout.addWidget(self._last_pos_label)
        layout.addWidget(meta_frame)

        return panel

    def _connect_signals(self) -> None:
        self._import_btn.clicked.connect(self._on_import_clicked)
        self._rename_btn.clicked.connect(self._on_rename_clicked)
        self._relocate_btn.clicked.connect(self._on_relocate_clicked)
        self._banner_relocate_btn.clicked.connect(self._on_relocate_clicked)
        self._refresh_btn.clicked.connect(lambda: self.refresh_runs_list())
        self._remove_btn.clicked.connect(self._on_remove_clicked)
        self._runs_list.currentItemChanged.connect(self._on_run_selected)
        self._runs_list.itemDoubleClicked.connect(self._on_run_double_clicked)
        self._player_widget.playback_error.connect(self._on_playback_error)
        self._player_widget.playback_paused.connect(self._on_playback_paused)
        self._player_widget.playback_stopped.connect(self._on_playback_stopped)
        self._marker_panel.marker_selected_seek.connect(self._on_marker_seek_requested)
        self._marker_panel.markers_changed.connect(self._update_status_bar)
        self._summary_panel.database_restored.connect(self._on_database_restored)

    def _set_run_actions_enabled(self, enabled: bool) -> None:
        for btn in (self._rename_btn, self._relocate_btn, self._remove_btn):
            btn.setEnabled(enabled)

    @staticmethod
    def _format_run_item_text(run: VideoRun) -> str:
        prefix = "[OK]" if run.is_available else "[Introuvable]"
        if run.last_position_seconds >= 1.0:
            return f"{prefix} {run.display_title()} ({run.formatted_last_position()})"
        return f"{prefix} {run.display_title()}"

    def _update_last_pos_display(self, run: Optional[VideoRun]) -> None:
        if run is None:
            self._last_pos_label.setText("Dernière position mémorisée : —")
            return
        if run.last_position_seconds >= 1.0:
            self._last_pos_label.setText(
                f"Dernière position mémorisée : {run.formatted_last_position()} (reprise auto)"
            )
        else:
            self._last_pos_label.setText("Dernière position mémorisée : 00:00 (début)")

    def _save_current_position(self, override_seconds: Optional[float] = None) -> None:
        if self._current_run is None or self._current_run.id is None:
            return
        if override_seconds is None and not self._player_widget.can_save_position():
            return
        pos = (
            override_seconds
            if override_seconds is not None
            else self._player_widget.current_time_seconds()
        )
        saved = self.run_service.save_playback_position(self._current_run.id, pos)
        self._current_run.last_position_seconds = saved
        self._update_last_pos_display(self._current_run)
        self._runs_list.viewport().update()

    def _on_playback_paused(self, position_seconds: float) -> None:
        self._save_current_position(override_seconds=position_seconds)

    def _on_playback_stopped(self) -> None:
        self._save_current_position(override_seconds=0.0)

    def _on_autosave_tick(self) -> None:
        if self._player_widget.is_playing():
            self._save_current_position()

    def _on_quick_add_marker(self) -> None:
        """Raccourci clavier M : ouvre la boîte de dialogue d'ajout de marqueur à l'instant courant."""
        if self._current_run is None or not self._current_run.is_available:
            return
        self._marker_panel.open_add_marker_dialog()

    def _update_status_bar(self) -> None:
        """Met à jour la barre d'état avec les compteurs de runs et de marqueurs."""
        n_runs = len(self._runs_by_id)
        n_missing = sum(1 for run in self._runs_by_id.values() if not run.is_available)
        n_markers = 0
        if self._current_run and self._current_run.id is not None:
            n_markers = self.marker_service.count_markers(self._current_run.id)

        parts = [f"{n_runs} vidéo{'s' if n_runs > 1 else ''}"]
        if n_missing:
            parts.append(f"{n_missing} introuvable{'s' if n_missing > 1 else ''}")
        parts.append(f"{n_markers} marqueur{'s' if n_markers > 1 else ''}")
        parts.append("SQLite local")
        self._status_runs_label.setText("  " + "  ·  ".join(parts))

    def refresh_runs_list(
        self, select_run_id: Optional[int] = None, force_reload: bool = False
    ) -> None:
        """Recharge la liste depuis SQLite et vérifie l'existence de chaque fichier."""
        self._save_current_position()
        self._summary_panel.save_if_dirty()
        target_id = select_run_id or (self._current_run.id if self._current_run else None)
        runs = self.run_service.list_runs()
        self._runs_by_id = {r.id: r for r in runs if r.id is not None}

        self._library_count_label.setText(
            f"{len(runs)} run{'s' if len(runs) > 1 else ''}"
        )
        self._library_stack.setCurrentWidget(
            self._runs_list if runs else self._empty_library_widget
        )

        self._runs_list.blockSignals(True)
        self._runs_list.clear()
        selected_row = -1
        for idx, run in enumerate(runs):
            item = QListWidgetItem(self._format_run_item_text(run))
            item.setData(Qt.UserRole, run.id)
            item.setData(RUN_OBJECT_ROLE, run)
            item.setSizeHint(QSize(0, RunItemDelegate.ROW_HEIGHT))
            item.setToolTip(f"{run.display_title()}\n{run.file_path}")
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
        self._update_status_bar()

    def _clear_selection(self) -> None:
        self._current_run = None
        self._set_run_actions_enabled(False)
        self._selected_title_label.setText("Aucune vidéo sélectionnée")
        self._orig_name_label.setText("Fichier d'origine sur disque : —")
        self._orig_path_label.setText("Chemin complet : —")
        self._update_last_pos_display(None)
        self._missing_banner.setVisible(False)
        self._player_widget.clear_video()
        self._marker_panel.set_run(None)
        self._summary_panel.set_run(None)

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
        if self._current_run is not None and self._current_run.id != run.id:
            self._save_current_position()

        self._current_run = run
        self._set_run_actions_enabled(True)
        available = self.run_service.verify_availability(run)

        self._selected_title_label.setText(run.display_title())
        self._orig_name_label.setText(
            f"Fichier d'origine sur disque (inchangé) : {run.original_filename}"
        )
        self._orig_path_label.setText(f"Chemin complet : {run.file_path}")
        self._update_last_pos_display(run)
        self._marker_panel.set_run(run)
        self._summary_panel.set_run(run)

        if available:
            self._missing_banner.setVisible(False)
            self._player_widget.load_video(
                run.file_path,
                start_position_seconds=run.last_position_seconds,
                force_reload=force_reload,
            )
        else:
            self._missing_banner.setVisible(True)
            self._player_widget.clear_video()

    def _on_marker_seek_requested(self, seconds: float) -> None:
        if self._current_run is None:
            return
        if not self._current_run.is_available:
            QMessageBox.information(
                self,
                "Fichier introuvable",
                "Le fichier vidéo associé est introuvable sur le disque.\n"
                "Utilisez « Relocaliser » pour retrouver le fichier puis cliquez de nouveau sur le marqueur.",
            )
            return
        self._player_widget.seek_to(seconds)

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

    def _on_run_double_clicked(self, item: QListWidgetItem) -> None:
        """Sélectionne la run double-cliquée puis ouvre le renommage virtuel."""
        run_id = item.data(Qt.UserRole)
        run = self._runs_by_id.get(run_id)
        if run is None:
            return
        if self._runs_list.currentItem() is not item:
            self._runs_list.setCurrentItem(item)
        self._on_rename_clicked()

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
        self._summary_panel.discard_changes()
        self._summary_panel.set_run(None)
        self.refresh_runs_list()

    def _on_database_restored(self) -> None:
        self._current_run = None
        self._summary_panel.discard_changes()
        self._summary_panel.set_run(None)
        self._marker_panel.set_run(None)
        self._player_widget.clear_video()
        self.refresh_runs_list(force_reload=True)

    def _on_playback_error(self, message: str) -> None:
        QMessageBox.warning(self, "Erreur de lecture vidéo", message)
