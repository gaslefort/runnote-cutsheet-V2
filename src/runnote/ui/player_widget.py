"""Widget lecteur vidéo intégré basé sur PySide6.QtMultimedia (QMediaPlayer + FFmpeg)."""

from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..models import format_seconds


class VideoPlayerWidget(QWidget):
    """Lecteur vidéo local autonome avec barre de progression, volume et gestion d'erreurs."""

    playback_error = Signal(str)
    position_seconds_changed = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._is_seeking = False
        self._duration_ms = 0
        self._current_source_path: Optional[Path] = None
        self._has_error = False

        self._audio_output = QAudioOutput(self)
        self._audio_output.setVolume(0.8)

        self._media_player = QMediaPlayer(self)
        self._media_player.setAudioOutput(self._audio_output)

        self._video_widget = QVideoWidget(self)
        self._video_widget.setMinimumHeight(340)
        self._video_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._video_widget.setStyleSheet("background-color: #0B111A; border-radius: 6px;")
        self._media_player.setVideoOutput(self._video_widget)

        self._build_ui()
        self._connect_signals()
        self._set_controls_enabled(False)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        layout.addWidget(self._video_widget, stretch=1)

        # Barre de progression + timecode
        timeline_row = QHBoxLayout()
        self._position_slider = QSlider(Qt.Horizontal, self)
        self._position_slider.setRange(0, 0)
        self._position_slider.setFocusPolicy(Qt.NoFocus)
        self._time_label = QLabel("00:00 / 00:00", self)
        self._time_label.setMinimumWidth(115)
        self._time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        timeline_row.addWidget(self._position_slider, stretch=1)
        timeline_row.addWidget(self._time_label)
        layout.addLayout(timeline_row)

        # Boutons de contrôle et volume
        controls_row = QHBoxLayout()
        self._play_pause_btn = QPushButton("Lire", self)
        self._stop_btn = QPushButton("Stop", self)
        self._back_5s_btn = QPushButton("-5 s", self)
        self._fwd_5s_btn = QPushButton("+5 s", self)

        # Empêche la touche Espace d'activer un bouton de commande par erreur
        for btn in (self._play_pause_btn, self._stop_btn, self._back_5s_btn, self._fwd_5s_btn):
            btn.setFocusPolicy(Qt.NoFocus)

        self._status_label = QLabel("", self)
        self._status_label.setObjectName("MutedText")

        self._volume_label = QLabel("Volume : 80 %", self)
        self._volume_label.setMinimumWidth(92)
        self._volume_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self._volume_slider = QSlider(Qt.Horizontal, self)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setSingleStep(1)
        self._volume_slider.setPageStep(5)
        self._volume_slider.setValue(80)
        self._volume_slider.setMaximumWidth(120)
        self._volume_slider.setFocusPolicy(Qt.StrongFocus)
        self._volume_slider.setToolTip(
            "Volume audio (cliquez sur la barre puis flèches gauche/droite : ±1 %)"
        )

        controls_row.addWidget(self._play_pause_btn)
        controls_row.addWidget(self._stop_btn)
        controls_row.addWidget(self._back_5s_btn)
        controls_row.addWidget(self._fwd_5s_btn)
        controls_row.addSpacing(8)
        controls_row.addWidget(self._status_label, stretch=1)
        controls_row.addWidget(self._volume_label)
        controls_row.addWidget(self._volume_slider)
        layout.addLayout(controls_row)

    def _connect_signals(self) -> None:
        self._play_pause_btn.clicked.connect(self.toggle_play_pause)
        self._stop_btn.clicked.connect(self.stop)
        self._back_5s_btn.clicked.connect(lambda: self.step_seconds(-5.0))
        self._fwd_5s_btn.clicked.connect(lambda: self.step_seconds(5.0))

        self._position_slider.sliderPressed.connect(self._on_slider_pressed)
        self._position_slider.sliderReleased.connect(self._on_slider_released)
        self._position_slider.sliderMoved.connect(self._on_slider_moved)
        self._volume_slider.valueChanged.connect(self._on_volume_changed)

        self._media_player.positionChanged.connect(self._on_position_changed)
        self._media_player.durationChanged.connect(self._on_duration_changed)
        self._media_player.playbackStateChanged.connect(self._on_state_changed)
        self._media_player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._media_player.errorOccurred.connect(self._on_media_error)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self._play_pause_btn,
            self._stop_btn,
            self._back_5s_btn,
            self._fwd_5s_btn,
            self._position_slider,
        ):
            widget.setEnabled(enabled)

    def load_video(self, file_path: str, force_reload: bool = False) -> None:
        """Charge une vidéo locale en lecture seule sans modifier le fichier source."""
        target = Path(file_path)
        if not target.is_file():
            self.clear_video()
            self.playback_error.emit(f"Fichier introuvable sur le disque : {file_path}")
            return

        resolved = target.resolve()
        if not force_reload and not self._has_error and self._current_source_path == resolved:
            return

        self._media_player.stop()
        self._current_source_path = resolved
        self._has_error = False
        self._duration_ms = 0
        self._position_slider.setRange(0, 0)
        self._update_time_label(0, 0)
        self._status_label.setText("Chargement de la vidéo en cours...")
        QApplication.processEvents()

        self._media_player.setSource(QUrl.fromLocalFile(str(resolved)))
        self._set_controls_enabled(True)

    def clear_video(self) -> None:
        """Réinitialise le lecteur lorsqu'aucune vidéo valide n'est chargée."""
        self._media_player.stop()
        self._media_player.setSource(QUrl())
        self._current_source_path = None
        self._has_error = False
        self._duration_ms = 0
        self._position_slider.setRange(0, 0)
        self._update_time_label(0, 0)
        self._status_label.setText("")
        self._set_controls_enabled(False)

    def toggle_play_pause(self) -> None:
        """Bascule entre lecture et pause si une vidéo est chargée."""
        if self._current_source_path is None or self._has_error:
            return
        if self._media_player.playbackState() == QMediaPlayer.PlayingState:
            self._media_player.pause()
        else:
            self._media_player.play()

    def stop(self) -> None:
        """Arrête la lecture et revient au début."""
        self._media_player.stop()

    def seek_to(self, seconds: float) -> None:
        """Positionne la lecture au temps demandé (en secondes)."""
        target_ms = max(0, int(seconds * 1000))
        if self._duration_ms > 0:
            target_ms = min(target_ms, self._duration_ms)
        self._media_player.setPosition(target_ms)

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
        self._media_player.setPosition(self._position_slider.value())

    def _on_volume_changed(self, value: int) -> None:
        self._audio_output.setVolume(value / 100.0)
        self._volume_label.setText(f"Volume : {value} %")

    def _on_position_changed(self, position_ms: int) -> None:
        if not self._is_seeking:
            self._position_slider.setValue(position_ms)
            self._update_time_label(position_ms, self._duration_ms)
        self.position_seconds_changed.emit(position_ms / 1000.0)

    def _on_duration_changed(self, duration_ms: int) -> None:
        self._duration_ms = duration_ms
        self._position_slider.setRange(0, duration_ms)
        self._update_time_label(self._media_player.position(), duration_ms)

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlayingState:
            self._play_pause_btn.setText("Pause")
        else:
            self._play_pause_btn.setText("Lire")

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status in (QMediaPlayer.LoadingMedia, QMediaPlayer.BufferingMedia):
            self._status_label.setText("Chargement de la vidéo en cours...")
        elif status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            self._status_label.setText("Prêt (Espace : Lire/Pause)")
        elif status == QMediaPlayer.EndOfMedia:
            self._status_label.setText("Fin de la vidéo")

    def _on_media_error(self, error: QMediaPlayer.Error, error_string: str) -> None:
        self._has_error = True
        self._status_label.setText("Erreur de lecture")
        detail = error_string.strip() or str(error)
        self._set_controls_enabled(False)
        self.playback_error.emit(
            "Impossible de décoder ce fichier vidéo.\n"
            "Le fichier est peut-être corrompu ou utilise un codec non pris en charge.\n"
            f"Détail technique : {detail}"
        )
