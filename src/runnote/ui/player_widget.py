"""Widget lecteur vidéo intégré basé sur PySide6.QtMultimedia (QMediaPlayer + FFmpeg)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter, QPaintEvent, QPalette, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..models import format_seconds
from .icon import build_app_icon


class _PausedFrameWidget(QWidget):
    """Affiche la dernière image vidéo décodée en pause (évite l'écran noir sous Windows)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = QPixmap()
        self.setMinimumHeight(340)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_image(self, image: QImage) -> None:
        """Met à jour l'image fixe affichée sans déformer le ratio."""
        self._pixmap = QPixmap.fromImage(image) if not image.isNull() else QPixmap()
        self.update()

    def clear_frame(self) -> None:
        """Efface l'image fixe affichée."""
        self._pixmap = QPixmap()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0B111A"))
        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)


class _FullscreenVideoWindow(QWidget):
    """Fenêtre dédiée au visionnage plein écran conservant le lecteur et ses contrôles."""

    escape_requested = Signal()
    closed_by_user = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.Window)
        self.setObjectName("FullscreenWindow")
        self.setWindowTitle("RunNote & CutSheet V2 — Plein écran")
        self.setWindowIcon(
            QApplication.windowIcon()
            if not QApplication.windowIcon().isNull()
            else build_app_icon()
        )
        self.setStyleSheet("QWidget#FullscreenWindow { background-color: #000000; }")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Escape, Qt.Key_F) and not event.isAutoRepeat():
            self.escape_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self.closed_by_user.emit()
        super().closeEvent(event)


class VideoPlayerWidget(QWidget):
    """Lecteur vidéo local autonome avec contrôles intégrés style YouTube et plein écran."""

    playback_error = Signal(str)
    position_seconds_changed = Signal(float)
    playback_paused = Signal(float)
    playback_stopped = Signal()
    fullscreen_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_seeking = False
        self._duration_ms = 0
        self._current_source_path: Optional[Path] = None
        self._has_error = False
        self._is_fullscreen = False
        self._fullscreen_window: Optional[_FullscreenVideoWindow] = None

        self._last_valid_frame: Optional[QVideoFrame] = None
        self._pending_initial_preview = False
        self._pending_initial_seek_ms = 0
        self._awaiting_preview_frame = False
        self._suppress_pause_save = False
        self._preview_target_ms = 0
        self._stale_preview_skips = 0

        self._preview_timeout = QTimer(self)
        self._preview_timeout.setSingleShot(True)
        self._preview_timeout.timeout.connect(self._on_preview_timeout)

        self._overlay_hide_timer = QTimer(self)
        self._overlay_hide_timer.setSingleShot(True)
        self._overlay_hide_timer.setInterval(2500)
        self._overlay_hide_timer.timeout.connect(self._auto_hide_overlay)

        self._audio_output = QAudioOutput(self)
        self._audio_output.setVolume(0.8)

        self._media_player = QMediaPlayer(self)
        self._media_player.setAudioOutput(self._audio_output)

        self._video_stage = QWidget(self)
        self._video_stage.setObjectName("VideoStage")
        self._video_stage.setMouseTracking(True)
        self._video_stage.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._video_widget = QVideoWidget(self._video_stage)
        self._video_widget.setMinimumHeight(340)
        self._video_widget.setMouseTracking(True)
        self._video_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        palette = self._video_widget.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("#0B111A"))
        self._video_widget.setAutoFillBackground(True)
        self._video_widget.setPalette(palette)
        self._media_player.setVideoOutput(self._video_widget)

        self._pause_canvas = _PausedFrameWidget(self._video_stage)
        self._pause_canvas.setMouseTracking(True)
        self._video_sink = self._video_widget.videoSink()

        self._video_stack = QStackedWidget(self._video_stage)
        self._video_stack.setMouseTracking(True)
        self._video_stack.addWidget(self._video_widget)
        self._video_stack.addWidget(self._pause_canvas)

        self._build_ui()
        self._connect_signals()
        self._install_interaction_filters()
        self._set_controls_enabled(False)

    def _build_ui(self) -> None:
        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)

        stage_layout = QGridLayout(self._video_stage)
        stage_layout.setContentsMargins(0, 0, 0, 0)
        stage_layout.setSpacing(0)
        stage_layout.addWidget(self._video_stack, 0, 0)

        # Barre de contrôle superposée façon YouTube dans le cadre vidéo
        self._controls_overlay = QFrame(self._video_stage)
        self._controls_overlay.setObjectName("PlayerOverlay")
        self._controls_overlay.setMouseTracking(True)
        self._controls_overlay.setStyleSheet("""
            QFrame#PlayerOverlay {
                background: qlineargradient(
                    x1: 0, y1: 0, x2: 0, y2: 1,
                    stop: 0 rgba(0, 0, 0, 0),
                    stop: 0.35 rgba(0, 0, 0, 105),
                    stop: 1 rgba(0, 0, 0, 175)
                );
                border: none;
            }
            QLabel#OverlayMutedText {
                color: rgba(230, 237, 243, 185);
                font-size: 11px;
                background: transparent;
            }
            QPushButton#PlayBtn {
                background-color: rgba(35, 134, 54, 95);
                color: #FFFFFF;
                border: 1px solid rgba(63, 185, 80, 130);
                border-radius: 4px;
                padding: 2px 9px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#PlayBtn:hover {
                background-color: rgba(46, 160, 67, 165);
            }
            QPushButton#PlayBtn:pressed {
                background-color: rgba(26, 127, 55, 190);
            }
            QPushButton#PlayBtn:disabled {
                background-color: transparent;
                color: rgba(255, 255, 255, 90);
                border-color: transparent;
            }
            QPushButton#OverlayBtn {
                background-color: transparent;
                color: rgba(240, 246, 252, 230);
                border: none;
                border-radius: 4px;
                padding: 2px 7px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton#OverlayBtn:hover {
                background-color: rgba(255, 255, 255, 36);
            }
            QPushButton#OverlayBtn:pressed {
                background-color: rgba(255, 255, 255, 58);
            }
            QPushButton#OverlayBtn:disabled {
                background-color: transparent;
                color: rgba(255, 255, 255, 85);
            }
            QComboBox {
                background-color: transparent;
                color: rgba(240, 246, 252, 230);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 4px;
                padding: 1px 5px;
                font-size: 11px;
            }
            QComboBox:hover {
                background-color: rgba(255, 255, 255, 28);
            }
            QComboBox QAbstractItemView {
                background-color: rgba(22, 27, 34, 240);
                color: #E6EDF3;
                selection-background-color: #1F6FEB;
            }
            QSlider {
                background: transparent;
                border: none;
                min-height: 16px;
            }
            QSlider:focus {
                background: transparent;
                border: none;
                outline: none;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: rgba(255, 255, 255, 65);
                border: none;
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #2F81F7;
                border: none;
                border-radius: 2px;
            }
            QSlider::add-page:horizontal {
                background: rgba(255, 255, 255, 65);
                border: none;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #FFFFFF;
                border: none;
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            QSlider::handle:horizontal:hover {
                background: #F0F6FC;
            }
            QSlider#TimelineSlider {
                background: transparent;
                border: none;
                min-height: 18px;
            }
            QSlider#TimelineSlider::groove:horizontal {
                height: 4px;
                background: rgba(255, 255, 255, 75);
                border: none;
                border-radius: 2px;
            }
            QSlider#TimelineSlider::sub-page:horizontal {
                background: #E11D48;
                border: none;
                border-radius: 2px;
            }
            QSlider#TimelineSlider::add-page:horizontal {
                background: rgba(255, 255, 255, 75);
                border: none;
                border-radius: 2px;
            }
            QSlider#TimelineSlider::handle:horizontal {
                background: #F43F5E;
                border: none;
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            QSlider#TimelineSlider::handle:horizontal:hover {
                background: #FB7185;
            }
        """)
        overlay_layout = QVBoxLayout(self._controls_overlay)
        overlay_layout.setContentsMargins(8, 6, 8, 4)
        overlay_layout.setSpacing(2)

        # Barre de progression pleine largeur en haut de l'overlay
        self._position_slider = QSlider(Qt.Horizontal, self._controls_overlay)
        self._position_slider.setRange(0, 0)
        self._position_slider.setFocusPolicy(Qt.NoFocus)
        self._position_slider.setObjectName("TimelineSlider")
        self._position_slider.setToolTip(
            "Timeline — cliquez ou glissez pour naviguer dans la vidéo"
        )
        self._position_slider.setAccessibleName("Timeline de lecture")
        overlay_layout.addWidget(self._position_slider)

        # Rangée 1 : transport + statut + timecode
        transport_row = QHBoxLayout()
        transport_row.setSpacing(4)
        self._play_pause_btn = QPushButton("Lire", self._controls_overlay)
        self._play_pause_btn.setObjectName("PlayBtn")
        self._stop_btn = QPushButton("Stop", self._controls_overlay)
        self._stop_btn.setObjectName("OverlayBtn")
        self._back_5s_btn = QPushButton("-5 s", self._controls_overlay)
        self._back_5s_btn.setObjectName("OverlayBtn")
        self._fwd_5s_btn = QPushButton("+5 s", self._controls_overlay)
        self._fwd_5s_btn.setObjectName("OverlayBtn")

        for btn in (self._play_pause_btn, self._stop_btn, self._back_5s_btn, self._fwd_5s_btn):
            btn.setFocusPolicy(Qt.NoFocus)

        self._play_pause_btn.setToolTip("Lire / Pause (Espace)")
        self._stop_btn.setToolTip("Arrêter la lecture et remettre la reprise à zéro")
        self._back_5s_btn.setToolTip("Reculer de 5 secondes")
        self._fwd_5s_btn.setToolTip("Avancer de 5 secondes")

        self._status_label = QLabel("", self._controls_overlay)
        self._status_label.setObjectName("OverlayMutedText")

        self._time_label = QLabel("00:00 / 00:00", self._controls_overlay)
        self._time_label.setMinimumWidth(100)
        self._time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._time_label.setStyleSheet(
            "color: #E6EDF3; font-size: 12px; font-weight: 600; "
            "font-family: 'Consolas', monospace; background: transparent;"
        )

        transport_row.addWidget(self._play_pause_btn)
        transport_row.addWidget(self._stop_btn)
        transport_row.addWidget(self._back_5s_btn)
        transport_row.addWidget(self._fwd_5s_btn)
        transport_row.addSpacing(6)
        transport_row.addWidget(self._status_label, stretch=1)
        transport_row.addWidget(self._time_label)
        overlay_layout.addLayout(transport_row)

        # Rangée 2 : vitesse + volume + plein écran
        settings_row = QHBoxLayout()
        settings_row.setSpacing(6)

        speed_label = QLabel("Vitesse", self._controls_overlay)
        speed_label.setObjectName("OverlayMutedText")
        self._speed_combo = QComboBox(self._controls_overlay)
        self._speed_combo.setFocusPolicy(Qt.NoFocus)
        self._speed_combo.setToolTip("Vitesse de lecture")
        self._speed_combo.setMinimumWidth(68)
        self._speed_combo.setMaximumWidth(78)
        _SPEED_OPTIONS = [
            ("0.25×", 0.25),
            ("0.5×", 0.5),
            ("0.75×", 0.75),
            ("1×", 1.0),
            ("1.25×", 1.25),
            ("1.5×", 1.5),
            ("2×", 2.0),
        ]
        for label, rate in _SPEED_OPTIONS:
            self._speed_combo.addItem(label, rate)
        self._speed_combo.setCurrentIndex(3)  # 1× par défaut

        self._volume_caption_label = QLabel("Volume", self._controls_overlay)
        self._volume_caption_label.setObjectName("OverlayMutedText")
        self._volume_label = QLabel("80 %", self._controls_overlay)
        self._volume_label.setMinimumWidth(36)
        self._volume_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._volume_label.setStyleSheet(
            "color: #C9D1D9; font-size: 12px; font-weight: 600; background: transparent;"
        )

        self._volume_slider = QSlider(Qt.Horizontal, self._controls_overlay)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setSingleStep(1)
        self._volume_slider.setPageStep(5)
        self._volume_slider.setValue(80)
        self._volume_slider.setMinimumWidth(72)
        self._volume_slider.setMaximumWidth(120)
        self._volume_slider.setFocusPolicy(Qt.StrongFocus)
        self._volume_slider.setToolTip(
            "Volume audio (cliquez sur la barre puis flèches gauche/droite : ±1 %)"
        )

        self._fullscreen_btn = QPushButton("Plein écran", self._controls_overlay)
        self._fullscreen_btn.setObjectName("OverlayBtn")
        self._fullscreen_btn.setFocusPolicy(Qt.NoFocus)
        self._fullscreen_btn.setToolTip(
            "Basculer en plein écran (F ou double-clic sur la vidéo · Échap pour quitter)"
        )

        settings_row.addWidget(speed_label)
        settings_row.addWidget(self._speed_combo)
        settings_row.addStretch(1)
        settings_row.addWidget(self._volume_caption_label)
        settings_row.addWidget(self._volume_slider)
        settings_row.addWidget(self._volume_label)
        settings_row.addWidget(self._fullscreen_btn)
        overlay_layout.addLayout(settings_row)

        stage_layout.addWidget(self._controls_overlay, 0, 0, Qt.AlignBottom)
        self._controls_overlay.raise_()
        self._root_layout.addWidget(self._video_stage)

    def _connect_signals(self) -> None:
        self._play_pause_btn.clicked.connect(self.toggle_play_pause)
        self._stop_btn.clicked.connect(self.stop)
        self._back_5s_btn.clicked.connect(lambda: self.step_seconds(-5.0))
        self._fwd_5s_btn.clicked.connect(lambda: self.step_seconds(5.0))
        self._fullscreen_btn.clicked.connect(self.toggle_fullscreen)

        self._position_slider.sliderPressed.connect(self._on_slider_pressed)
        self._position_slider.sliderReleased.connect(self._on_slider_released)
        self._position_slider.sliderMoved.connect(self._on_slider_moved)
        self._volume_slider.valueChanged.connect(self._on_volume_changed)
        self._speed_combo.currentIndexChanged.connect(self._on_speed_changed)

        self._media_player.positionChanged.connect(self._on_position_changed)
        self._media_player.durationChanged.connect(self._on_duration_changed)
        self._media_player.seekableChanged.connect(self._on_seekable_changed)
        self._media_player.playbackStateChanged.connect(self._on_state_changed)
        self._media_player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._media_player.errorOccurred.connect(self._on_media_error)
        self._video_sink.videoFrameChanged.connect(self._on_video_frame_changed)

    def _install_interaction_filters(self) -> None:
        for w in (
            self._video_stage,
            self._video_stack,
            self._video_widget,
            self._pause_canvas,
            self._controls_overlay,
        ):
            w.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype in (QEvent.MouseMove, QEvent.Enter, QEvent.MouseButtonPress):
            self._reveal_overlay()
        elif etype == QEvent.Leave and not self._video_stage.underMouse():
            self._schedule_overlay_hide()
        elif etype == QEvent.MouseButtonDblClick and watched in (
            self._video_widget,
            self._pause_canvas,
        ):
            self.toggle_fullscreen()
            return True
        return super().eventFilter(watched, event)

    def _reveal_overlay(self) -> None:
        self._controls_overlay.setVisible(True)
        self._controls_overlay.raise_()
        self._schedule_overlay_hide()

    def _schedule_overlay_hide(self) -> None:
        if (
            self._media_player.playbackState() == QMediaPlayer.PlayingState
            and not self._awaiting_preview_frame
            and not self._is_seeking
            and not self._speed_combo.view().isVisible()
        ):
            self._overlay_hide_timer.start()
        else:
            self._overlay_hide_timer.stop()

    def _auto_hide_overlay(self) -> None:
        if (
            self._media_player.playbackState() == QMediaPlayer.PlayingState
            and not self._awaiting_preview_frame
            and not self._is_seeking
            and not self._controls_overlay.underMouse()
            and not self._speed_combo.view().isVisible()
        ):
            self._controls_overlay.setVisible(False)

    def is_fullscreen(self) -> bool:
        """Indique si le lecteur vidéo est actuellement en plein écran."""
        return self._is_fullscreen

    def toggle_fullscreen(self) -> None:
        """Bascule entre le mode intégré et le visionnage plein écran."""
        if self._is_fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def enter_fullscreen(self) -> None:
        """Affiche la vidéo et ses contrôles superposés en plein écran."""
        if self._is_fullscreen:
            return
        if self._fullscreen_window is None:
            self._fullscreen_window = _FullscreenVideoWindow()
            self._fullscreen_window.escape_requested.connect(self.exit_fullscreen)
            self._fullscreen_window.closed_by_user.connect(self._on_fullscreen_window_closed)

        self._root_layout.removeWidget(self._video_stage)
        self._fullscreen_window._layout.addWidget(self._video_stage)
        self._video_stage.setParent(self._fullscreen_window)
        self._is_fullscreen = True
        self._fullscreen_btn.setText("Quitter")
        self._fullscreen_window.showFullScreen()
        self._reveal_overlay()
        self.fullscreen_changed.emit(True)

    def exit_fullscreen(self) -> None:
        """Quitte le plein écran et replace le lecteur dans la fenêtre principale."""
        if not self._is_fullscreen:
            return
        self._restore_stage_from_fullscreen()
        if self._fullscreen_window is not None:
            self._fullscreen_window.hide()
        self.fullscreen_changed.emit(False)

    def _on_fullscreen_window_closed(self) -> None:
        if self._is_fullscreen:
            self._restore_stage_from_fullscreen()
            self.fullscreen_changed.emit(False)

    def _restore_stage_from_fullscreen(self) -> None:
        if self._fullscreen_window is not None:
            self._fullscreen_window._layout.removeWidget(self._video_stage)
        self._video_stage.setParent(self)
        self._root_layout.addWidget(self._video_stage)
        self._is_fullscreen = False
        self._fullscreen_btn.setText("Plein écran")
        self._reveal_overlay()

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self._play_pause_btn,
            self._stop_btn,
            self._back_5s_btn,
            self._fwd_5s_btn,
            self._position_slider,
        ):
            widget.setEnabled(enabled)

    def _cancel_preview_state(self) -> None:
        self._pending_initial_preview = False
        self._awaiting_preview_frame = False
        self._suppress_pause_save = False
        self._preview_target_ms = 0
        self._stale_preview_skips = 0
        self._preview_timeout.stop()
        self._audio_output.setMuted(False)

    def _start_frame_preview(self, suppress_save: bool = False, target_ms: int = 0) -> None:
        """Décode une seule image en sourdine afin d'afficher la frame au chargement ou après un saut en pause."""
        if not self._media_player.hasVideo():
            return
        self._suppress_pause_save = suppress_save
        self._awaiting_preview_frame = True
        self._preview_target_ms = target_ms
        self._stale_preview_skips = 0
        self._audio_output.setMuted(True)
        self._preview_timeout.start(3500)
        self._media_player.play()

    def _show_paused_frame(self) -> None:
        if self._last_valid_frame is not None and self._last_valid_frame.isValid():
            image = self._last_valid_frame.toImage()
            if not image.isNull():
                self._pause_canvas.set_image(image)
                self._video_stack.setCurrentWidget(self._pause_canvas)

    def _complete_frame_preview(self) -> None:
        if self._current_source_path is None:
            self._suppress_pause_save = False
            self._audio_output.setMuted(False)
            return
        self._media_player.pause()
        self._audio_output.setMuted(False)
        self._show_paused_frame()

    def _on_preview_timeout(self) -> None:
        if self._awaiting_preview_frame:
            self._awaiting_preview_frame = False
            self._preview_target_ms = 0
            self._stale_preview_skips = 0
            self._media_player.pause()
            self._audio_output.setMuted(False)
            self._show_paused_frame()

    def _try_start_initial_preview(self) -> None:
        """Applique la position sauvegardée une fois le média chargé et prêt à se déplacer."""
        if not self._pending_initial_preview:
            return
        if self._media_player.mediaStatus() not in (
            QMediaPlayer.LoadedMedia,
            QMediaPlayer.BufferedMedia,
        ):
            return
        duration_ms = self._duration_ms or self._media_player.duration()
        target_ms = 0
        if self._pending_initial_seek_ms > 0:
            if not self._media_player.isSeekable() or duration_ms <= 0:
                return
            if self._pending_initial_seek_ms < duration_ms - 1000:
                target_ms = self._pending_initial_seek_ms
            self._pending_initial_seek_ms = 0

        self._pending_initial_preview = False
        if target_ms > 0:
            self._media_player.setPosition(target_ms)
        self._start_frame_preview(suppress_save=True, target_ms=target_ms)

    def load_video(
        self,
        file_path: str,
        start_position_seconds: float = 0.0,
        force_reload: bool = False,
    ) -> None:
        """Charge une vidéo locale en lecture seule sans modifier le fichier source."""
        target = Path(file_path)
        if not target.is_file():
            self.clear_video()
            self.playback_error.emit(f"Fichier introuvable sur le disque : {file_path}")
            return

        resolved = target.resolve()
        if not force_reload and not self._has_error and self._current_source_path == resolved:
            return

        self._cancel_preview_state()
        self._media_player.stop()
        self._current_source_path = resolved
        self._has_error = False
        self._last_valid_frame = None
        self._pause_canvas.clear_frame()
        self._video_stack.setCurrentWidget(self._pause_canvas)
        self._duration_ms = 0
        self._position_slider.setRange(0, 0)
        self._update_time_label(0, 0)
        self._status_label.setText("Chargement de la vidéo en cours...")
        seek_ms = max(0, int(start_position_seconds * 1000))
        self._pending_initial_seek_ms = seek_ms if seek_ms >= 500 else 0
        self._pending_initial_preview = True
        QApplication.processEvents()

        self._media_player.setSource(QUrl.fromLocalFile(str(resolved)))
        self._speed_combo.setCurrentIndex(3)  # Réinitialise à 1×
        self._media_player.setPlaybackRate(1.0)
        self._set_controls_enabled(True)

    def clear_video(self) -> None:
        """Réinitialise le lecteur lorsqu'aucune vidéo valide n'est chargée."""
        self.exit_fullscreen()
        self._cancel_preview_state()
        self._pending_initial_seek_ms = 0
        self._media_player.stop()
        self._media_player.setSource(QUrl())
        self._current_source_path = None
        self._has_error = False
        self._last_valid_frame = None
        self._pause_canvas.clear_frame()
        self._video_stack.setCurrentWidget(self._pause_canvas)
        self._duration_ms = 0
        self._position_slider.setRange(0, 0)
        self._update_time_label(0, 0)
        self._status_label.setText("")
        self._set_controls_enabled(False)
        self._reveal_overlay()

    def is_playing(self) -> bool:
        """Indique si la lecture est actuellement active."""
        return self._media_player.playbackState() == QMediaPlayer.PlayingState

    def can_save_position(self) -> bool:
        """Indique si la position courante peut être sauvegardée sans écraser la reprise."""
        return (
            self._current_source_path is not None
            and not self._has_error
            and not self._pending_initial_preview
            and not self._awaiting_preview_frame
            and self._pending_initial_seek_ms == 0
        )

    def toggle_play_pause(self) -> None:
        """Bascule entre lecture et pause si une vidéo est chargée."""
        if self._current_source_path is None or self._has_error:
            return
        if self._media_player.playbackState() == QMediaPlayer.PlayingState:
            self._cancel_preview_state()
            self._media_player.pause()
        else:
            self._cancel_preview_state()
            self._video_stack.setCurrentWidget(self._video_widget)
            self._media_player.play()

    def stop(self) -> None:
        """Arrête la lecture et remet la reprise à zéro."""
        self._cancel_preview_state()
        self._pending_initial_seek_ms = 0
        self._media_player.stop()
        self._pause_canvas.clear_frame()
        self._video_stack.setCurrentWidget(self._pause_canvas)
        self.playback_stopped.emit()

    def seek_to(self, seconds: float) -> None:
        """Positionne la lecture au temps demandé (en secondes)."""
        if self._current_source_path is None or self._has_error:
            return
        target_ms = max(0, int(seconds * 1000))
        if self._duration_ms > 0:
            target_ms = min(target_ms, self._duration_ms)
        self._media_player.setPosition(target_ms)
        if self._media_player.playbackState() != QMediaPlayer.PlayingState:
            self._start_frame_preview(target_ms=target_ms)

    def step_seconds(self, delta_seconds: float) -> None:
        """Avance ou recule la lecture d'un décalage relatif en secondes."""
        self.seek_to(self.current_time_seconds() + delta_seconds)

    def current_time_seconds(self) -> float:
        """Retourne la position courante de lecture en secondes."""
        return self._media_player.position() / 1000.0

    def _update_time_label(self, position_ms: int, duration_ms: int) -> None:
        cur = format_seconds(position_ms / 1000.0)
        tot = format_seconds(duration_ms / 1000.0)
        self._time_label.setText(f"{cur} / {tot}")

    def _on_slider_pressed(self) -> None:
        self._is_seeking = True
        self._overlay_hide_timer.stop()

    def _on_slider_moved(self, value_ms: int) -> None:
        self._update_time_label(value_ms, self._duration_ms)

    def _on_slider_released(self) -> None:
        self._is_seeking = False
        target_ms = self._position_slider.value()
        self._media_player.setPosition(target_ms)
        if self._media_player.playbackState() != QMediaPlayer.PlayingState:
            self._start_frame_preview(target_ms=target_ms)
        self._schedule_overlay_hide()

    def _on_volume_changed(self, value: int) -> None:
        self._audio_output.setVolume(value / 100.0)
        self._volume_label.setText(f"{value} %")

    def _on_speed_changed(self, _index: int) -> None:
        """Applique la vitesse de lecture sélectionnée par l'utilisateur."""
        rate = self._speed_combo.currentData()
        if rate is not None:
            self._media_player.setPlaybackRate(float(rate))

    def _on_video_frame_changed(self, frame: QVideoFrame) -> None:
        if not frame.isValid():
            return
        if self._awaiting_preview_frame:
            frame_ms = frame.startTime() / 1000.0 if frame.startTime() >= 0 else -1.0
            if (
                self._preview_target_ms >= 1000
                and 0.0 <= frame_ms < 500.0
                and self._stale_preview_skips < 5
            ):
                self._stale_preview_skips += 1
                return
            self._last_valid_frame = frame
            self._awaiting_preview_frame = False
            self._preview_target_ms = 0
            self._stale_preview_skips = 0
            self._preview_timeout.stop()
            QTimer.singleShot(0, self._complete_frame_preview)
            return

        self._last_valid_frame = frame
        if self._media_player.playbackState() == QMediaPlayer.PausedState:
            self._show_paused_frame()

    def _on_position_changed(self, position_ms: int) -> None:
        if not self._is_seeking:
            self._position_slider.setValue(position_ms)
            self._update_time_label(position_ms, self._duration_ms)
        self.position_seconds_changed.emit(position_ms / 1000.0)

    def _on_duration_changed(self, duration_ms: int) -> None:
        self._duration_ms = duration_ms
        self._position_slider.setRange(0, duration_ms)
        self._update_time_label(self._media_player.position(), duration_ms)

    def _on_seekable_changed(self, seekable: bool) -> None:
        if seekable:
            self._try_start_initial_preview()

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlayingState:
            self._play_pause_btn.setText("Pause")
            if not self._awaiting_preview_frame:
                self._video_stack.setCurrentWidget(self._video_widget)
                self._schedule_overlay_hide()
        elif state == QMediaPlayer.PausedState:
            self._play_pause_btn.setText("Lire")
            self._show_paused_frame()
            self._reveal_overlay()
            if not self._awaiting_preview_frame:
                if self._suppress_pause_save:
                    self._suppress_pause_save = False
                else:
                    self.playback_paused.emit(self.current_time_seconds())
        else:
            self._play_pause_btn.setText("Lire")
            self._reveal_overlay()

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (QMediaPlayer.LoadingMedia, QMediaPlayer.BufferingMedia):
            self._status_label.setText("Chargement de la vidéo en cours...")
        elif status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            self._status_label.setText("Prêt")
            self._try_start_initial_preview()
        elif status == QMediaPlayer.EndOfMedia:
            self._cancel_preview_state()
            self._status_label.setText("Fin de la vidéo")
            self._reveal_overlay()
            self.playback_stopped.emit()

    def _on_media_error(self, error: QMediaPlayer.Error, error_string: str) -> None:
        self._cancel_preview_state()
        self._has_error = True
        self._status_label.setText("Erreur de lecture")
        detail = error_string.strip() or str(error)
        self._set_controls_enabled(False)
        self._reveal_overlay()
        self.playback_error.emit(
            "Impossible de décoder ce fichier vidéo.\n"
            "Le fichier est peut-être corrompu ou utilise un codec non pris en charge.\n"
            f"Détail technique : {detail}"
        )
