"""Widget lecteur vidéo intégré basé sur PySide6.QtMultimedia (QMediaPlayer + FFmpeg)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPaintEvent, QPalette, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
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
        else:
            painter.setPen(QColor("#475569"))
            font = QFont(self.font())
            font.setPointSizeF(max(11.0, self.font().pointSizeF() + 1.0))
            painter.setFont(font)
            painter.drawText(
                self.rect(),
                Qt.AlignCenter,
                "Aucune vidéo chargée\nImportez ou sélectionnez une run dans la bibliothèque",
            )


class VideoPlayerWidget(QWidget):
    """Lecteur vidéo local autonome avec aperçu initial, maintien d'image en pause et gestion d'erreurs."""

    playback_error = Signal(str)
    position_seconds_changed = Signal(float)
    playback_paused = Signal(float)
    playback_stopped = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_seeking = False
        self._duration_ms = 0
        self._current_source_path: Optional[Path] = None
        self._has_error = False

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

        self._audio_output = QAudioOutput(self)
        self._audio_output.setVolume(0.8)

        self._media_player = QMediaPlayer(self)
        self._media_player.setAudioOutput(self._audio_output)

        self._video_widget = QVideoWidget(self)
        self._video_widget.setMinimumHeight(340)
        self._video_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        palette = self._video_widget.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("#0B111A"))
        self._video_widget.setAutoFillBackground(True)
        self._video_widget.setPalette(palette)
        self._media_player.setVideoOutput(self._video_widget)

        self._pause_canvas = _PausedFrameWidget(self)
        self._video_sink = self._video_widget.videoSink()

        self._video_stack = QStackedWidget(self)
        self._video_stack.addWidget(self._video_widget)
        self._video_stack.addWidget(self._pause_canvas)

        self._build_ui()
        self._connect_signals()
        self._set_controls_enabled(False)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        layout.addWidget(self._video_stack, stretch=1)

        # Barre de progression + timecode
        timeline_row = QHBoxLayout()
        timeline_row.setSpacing(8)
        self._position_slider = QSlider(Qt.Horizontal, self)
        self._position_slider.setRange(0, 0)
        self._position_slider.setFocusPolicy(Qt.NoFocus)
        self._position_slider.setObjectName("TimelineSlider")
        self._time_label = QLabel("00:00 / 00:00", self)
        self._time_label.setMinimumWidth(115)
        self._time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._time_label.setStyleSheet("color: #93C5FD; font-size: 12px; font-weight: 600; font-family: 'Consolas', monospace;")

        timeline_row.addWidget(self._position_slider, stretch=1)
        timeline_row.addWidget(self._time_label)
        layout.addLayout(timeline_row)

        # Rangée 1 : boutons de transport
        transport_row = QHBoxLayout()
        transport_row.setSpacing(4)
        self._play_pause_btn = QPushButton("▶  Lire", self)
        self._play_pause_btn.setObjectName("PlayBtn")
        self._stop_btn = QPushButton("■  Stop", self)
        self._stop_btn.setObjectName("SecondaryBtn")
        self._back_5s_btn = QPushButton("⟲ −5s", self)
        self._back_5s_btn.setObjectName("SecondaryBtn")
        self._fwd_5s_btn = QPushButton("⟳ +5s", self)
        self._fwd_5s_btn.setObjectName("SecondaryBtn")

        for btn in (self._play_pause_btn, self._stop_btn, self._back_5s_btn, self._fwd_5s_btn):
            btn.setFocusPolicy(Qt.NoFocus)

        self._play_pause_btn.setToolTip("Lire / Pause (Espace)")
        self._stop_btn.setToolTip("Arrêter la lecture et remettre la reprise à zéro")
        self._back_5s_btn.setToolTip("Reculer de 5 secondes")
        self._fwd_5s_btn.setToolTip("Avancer de 5 secondes")
        self._position_slider.setToolTip(
            "Timeline — cliquez ou glissez pour naviguer dans la vidéo"
        )
        self._position_slider.setAccessibleName("Timeline de lecture")
        self._status_label = QLabel("", self)
        self._status_label.setObjectName("MutedText")

        transport_row.addWidget(self._play_pause_btn)
        transport_row.addWidget(self._stop_btn)
        transport_row.addWidget(self._back_5s_btn)
        transport_row.addWidget(self._fwd_5s_btn)
        transport_row.addSpacing(6)
        transport_row.addWidget(self._status_label, stretch=1)
        layout.addLayout(transport_row)

        # Rangée 2 : vitesse + volume (sur une ligne séparée pour éviter le débordement)
        settings_row = QHBoxLayout()
        settings_row.setSpacing(6)

        # Contrôle de vitesse de lecture (Priorité 2 du cahier de charge)
        speed_label = QLabel("⚡ Vitesse :", self)
        speed_label.setObjectName("MutedText")
        self._speed_combo = QComboBox(self)
        self._speed_combo.setFocusPolicy(Qt.NoFocus)
        self._speed_combo.setToolTip("Vitesse de lecture")
        self._speed_combo.setMinimumWidth(72)
        self._speed_combo.setMaximumWidth(80)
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

        self._volume_icon_label = QLabel("🔊", self)
        self._volume_label = QLabel("80 %", self)
        self._volume_label.setMinimumWidth(36)
        self._volume_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._volume_label.setStyleSheet("color: #93C5FD; font-size: 12px; font-weight: 600;")

        self._volume_slider = QSlider(Qt.Horizontal, self)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setSingleStep(1)
        self._volume_slider.setPageStep(5)
        self._volume_slider.setValue(80)
        self._volume_slider.setMinimumWidth(80)
        self._volume_slider.setMaximumWidth(140)
        self._volume_slider.setFocusPolicy(Qt.StrongFocus)
        self._volume_slider.setToolTip(
            "Volume audio (cliquez sur la barre puis flèches gauche/droite : ±1 %)"
        )

        settings_row.addWidget(speed_label)
        settings_row.addWidget(self._speed_combo)
        settings_row.addStretch(1)
        settings_row.addWidget(self._volume_icon_label)
        settings_row.addWidget(self._volume_slider)
        settings_row.addWidget(self._volume_label)
        layout.addLayout(settings_row)

    def _connect_signals(self) -> None:
        self._play_pause_btn.clicked.connect(self.toggle_play_pause)
        self._stop_btn.clicked.connect(self.stop)
        self._back_5s_btn.clicked.connect(lambda: self.step_seconds(-5.0))
        self._fwd_5s_btn.clicked.connect(lambda: self.step_seconds(5.0))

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

    def _on_slider_moved(self, value_ms: int) -> None:
        self._update_time_label(value_ms, self._duration_ms)

    def _on_slider_released(self) -> None:
        self._is_seeking = False
        target_ms = self._position_slider.value()
        self._media_player.setPosition(target_ms)
        if self._media_player.playbackState() != QMediaPlayer.PlayingState:
            self._start_frame_preview(target_ms=target_ms)

    def _on_volume_changed(self, value: int) -> None:
        self._audio_output.setVolume(value / 100.0)
        self._volume_label.setText(f"{value} %")
        # Mise à jour de l'icône volume selon le niveau
        if value == 0:
            self._volume_icon_label.setText("🔇")
        elif value < 40:
            self._volume_icon_label.setText("🔉")
        else:
            self._volume_icon_label.setText("🔊")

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
            self._play_pause_btn.setText("⏸  Pause")
            if not self._awaiting_preview_frame:
                self._video_stack.setCurrentWidget(self._video_widget)
        elif state == QMediaPlayer.PausedState:
            self._play_pause_btn.setText("▶  Lire")
            self._show_paused_frame()
            if not self._awaiting_preview_frame:
                if self._suppress_pause_save:
                    self._suppress_pause_save = False
                else:
                    self.playback_paused.emit(self.current_time_seconds())
        else:
            self._play_pause_btn.setText("▶  Lire")

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (QMediaPlayer.LoadingMedia, QMediaPlayer.BufferingMedia):
            self._status_label.setText("Chargement de la vidéo en cours...")
        elif status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            self._status_label.setText("Prêt (Espace : Lire/Pause · M : Marqueur)")
            self._try_start_initial_preview()
        elif status == QMediaPlayer.EndOfMedia:
            self._cancel_preview_state()
            self._status_label.setText("Fin de la vidéo")
            self.playback_stopped.emit()

    def _on_media_error(self, error: QMediaPlayer.Error, error_string: str) -> None:
        self._cancel_preview_state()
        self._has_error = True
        self._status_label.setText("Erreur de lecture")
        detail = error_string.strip() or str(error)
        self._set_controls_enabled(False)
        self.playback_error.emit(
            "Impossible de décoder ce fichier vidéo.\n"
            "Le fichier est peut-être corrompu ou utilise un codec non pris en charge.\n"
            f"Détail technique : {detail}"
        )
