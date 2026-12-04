"""Panneau des marqueurs temporels interactifs pour RunNote & CutSheet (V2 — Incrément 2)."""

from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..models import (
    Marker,
    MarkerType,
    VideoRun,
    format_iso_datetime_for_display,
    format_seconds_precise,
    parse_timecode,
)
from ..services import MarkerService
from .delegates import MARKER_OBJECT_ROLE, MarkerItemDelegate


class _MarkerDialog(QDialog):
    """Boîte de dialogue partagée pour créer ou modifier un marqueur temporel."""

    def __init__(
        self,
        title: str,
        initial_time: float,
        initial_type: str = MarkerType.SPLIT.value,
        initial_label: str = "",
        initial_description: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(380)
        self.parsed_time_seconds: float = initial_time

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self._time_edit = QLineEdit(format_seconds_precise(initial_time), self)
        self._time_edit.setPlaceholderText("Ex. 02:15 ou 01:02:15.5 ou 135.5")

        self._type_combo = QComboBox(self)
        for mtype in MarkerType:
            self._type_combo.addItem(mtype.value)
        idx = self._type_combo.findText(initial_type)
        if idx >= 0:
            self._type_combo.setCurrentIndex(idx)

        self._label_edit = QLineEdit(initial_label, self)
        self._label_edit.setPlaceholderText("Ex. Boss phase 2, Cut intro, Reset saut...")

        self._desc_edit = QPlainTextEdit(initial_description, self)
        self._desc_edit.setPlaceholderText("Description ou idée de montage (facultatif)")
        self._desc_edit.setMaximumHeight(85)

        form.addRow("Timecode :", self._time_edit)
        form.addRow("Type :", self._type_combo)
        form.addRow("Titre / Label * :", self._label_edit)
        form.addRow("Description :", self._desc_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.button(QDialogButtonBox.Ok).setText("Enregistrer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._label_edit.setFocus()

    def _validate_and_accept(self) -> None:
        try:
            self.parsed_time_seconds = parse_timecode(self._time_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Timecode invalide", str(exc))
            self._time_edit.setFocus()
            return

        if not self._label_edit.text().strip():
            QMessageBox.warning(
                self,
                "Titre manquant",
                "Veuillez saisir un titre court pour ce marqueur.",
            )
            self._label_edit.setFocus()
            return

        self.accept()

    def values(self) -> tuple[float, str, str, str]:
        """Retourne (time_seconds, marker_type, label, description)."""
        return (
            self.parsed_time_seconds,
            self._type_combo.currentText(),
            self._label_edit.text().strip(),
            self._desc_edit.toPlainText().strip(),
        )


class MarkerPanelWidget(QFrame):
    """Panneau affichant et gérant les marqueurs temporels d'une run sélectionnée."""

    marker_selected_seek = Signal(float)
    markers_changed = Signal()

    def __init__(
        self,
        marker_service: MarkerService,
        get_current_time_cb: Callable[[], float],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("PanelCard")
        self._marker_service = marker_service
        self._get_current_time = get_current_time_cb
        self._current_run: Optional[VideoRun] = None
        self._markers_by_id: dict[int, Marker] = {}

        self._build_ui()
        self._connect_signals()
        self._set_run_controls_enabled(False)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        title = QLabel("📍  Marqueurs temporels", self)
        title.setObjectName("SectionTitle")
        self._count_label = QLabel("0", self)
        self._count_label.setObjectName("CountPill")
        self._count_label.setToolTip("Nombre de marqueurs affichés")
        self._filter_combo = QComboBox(self)
        self._filter_combo.addItem("Tous")
        for mtype in MarkerType:
            self._filter_combo.addItem(mtype.value)
        self._filter_combo.setFocusPolicy(Qt.NoFocus)
        self._filter_combo.setToolTip("Filtrer les marqueurs par type")

        header_row.addWidget(title, stretch=1)
        header_row.addWidget(self._count_label)
        header_row.addWidget(self._filter_combo)
        layout.addLayout(header_row)

        self._add_btn = QPushButton("＋  Marqueur à l'instant courant", self)
        self._add_btn.setFocusPolicy(Qt.NoFocus)
        self._add_btn.setToolTip("Ajouter un marqueur au timecode courant (raccourci : M)")
        layout.addWidget(self._add_btn)

        self._markers_list = QListWidget(self)
        self._markers_list.setItemDelegate(MarkerItemDelegate(self._markers_list))
        self._markers_list.setUniformItemSizes(True)
        self._markers_list.setMouseTracking(True)
        self._markers_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._markers_list.setAccessibleName("Liste des marqueurs")
        self._markers_list.setToolTip(
            "Clic : sauter à l'instant du marqueur · Double-clic : modifier"
        )
        layout.addWidget(self._markers_list, stretch=1)

        # Détail du marqueur sélectionné
        detail_frame = QFrame(self)
        detail_frame.setObjectName("DetailFrame")
        detail_layout = QVBoxLayout(detail_frame)
        detail_layout.setContentsMargins(8, 6, 8, 6)
        detail_layout.setSpacing(2)
        self._detail_label = QLabel("Sélectionnez ou cliquez sur un marqueur.", detail_frame)
        self._detail_label.setObjectName("MutedText")
        self._detail_label.setWordWrap(True)
        detail_layout.addWidget(self._detail_label)
        layout.addWidget(detail_frame)

        # Boutons Modifier / Supprimer
        actions_row = QHBoxLayout()
        self._edit_btn = QPushButton("✏️ Modifier", self)
        self._edit_btn.setObjectName("SecondaryBtn")
        self._edit_btn.setToolTip("Modifier le marqueur sélectionné (double-clic)")
        self._delete_btn = QPushButton("🗑️ Supprimer", self)
        self._delete_btn.setObjectName("DangerBtn")
        self._delete_btn.setToolTip("Supprimer le marqueur sélectionné")
        for btn in (self._edit_btn, self._delete_btn):
            btn.setFocusPolicy(Qt.NoFocus)
        actions_row.addWidget(self._edit_btn)
        actions_row.addWidget(self._delete_btn)
        layout.addLayout(actions_row)

    def _connect_signals(self) -> None:
        self._add_btn.clicked.connect(self._on_add_clicked)
        self._edit_btn.clicked.connect(self._on_edit_clicked)
        self._delete_btn.clicked.connect(self._on_delete_clicked)
        self._filter_combo.currentTextChanged.connect(lambda _t: self.refresh_markers())
        self._markers_list.itemClicked.connect(self._on_item_clicked)
        self._markers_list.itemDoubleClicked.connect(lambda _item: self._on_edit_clicked())
        self._markers_list.currentItemChanged.connect(self._on_current_item_changed)

    def _set_run_controls_enabled(self, enabled: bool) -> None:
        self._add_btn.setEnabled(enabled)
        self._filter_combo.setEnabled(enabled)
        if not enabled:
            self._edit_btn.setEnabled(False)
            self._delete_btn.setEnabled(False)

    def set_run(self, run: Optional[VideoRun]) -> None:
        """Associe une run au panneau et recharge ses marqueurs depuis SQLite."""
        self._current_run = run
        self._set_run_controls_enabled(run is not None and run.id is not None)
        self.refresh_markers()

    def open_add_marker_dialog(self) -> None:
        """Point d'entrée public pour le raccourci clavier M : ouvre la boîte d'ajout."""
        self._on_add_clicked()

    def refresh_markers(self, select_marker_id: Optional[int] = None) -> None:
        """Recharge la liste des marqueurs triée chronologiquement depuis SQLite."""
        self._markers_list.blockSignals(True)
        self._markers_list.clear()
        self._markers_by_id.clear()
        self._count_label.setText("0")
        self._edit_btn.setEnabled(False)
        self._delete_btn.setEnabled(False)

        if self._current_run is None or self._current_run.id is None:
            self._markers_list.blockSignals(False)
            self._detail_label.setText("Aucune vidéo sélectionnée.")
            self.markers_changed.emit()
            return

        selected_filter = self._filter_combo.currentText()
        type_filter = None if selected_filter == "Tous" else selected_filter
        markers = self._marker_service.list_markers(
            self._current_run.id, marker_type_filter=type_filter
        )
        self._count_label.setText(str(len(markers)))

        selected_row = -1
        for idx, marker in enumerate(markers):
            if marker.id is None:
                continue
            self._markers_by_id[marker.id] = marker
            text = f"[{marker.formatted_timecode()}]  ({marker.marker_type})  {marker.label}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, marker.id)
            item.setData(MARKER_OBJECT_ROLE, marker)
            item.setSizeHint(QSize(0, MarkerItemDelegate.ROW_HEIGHT))
            tooltip = marker.description or marker.label
            item.setToolTip(tooltip)
            self._markers_list.addItem(item)
            if select_marker_id is not None and marker.id == select_marker_id:
                selected_row = idx

        self._markers_list.blockSignals(False)

        if selected_row >= 0:
            self._markers_list.setCurrentRow(selected_row)
        elif not markers:
            self._detail_label.setText(
                "Aucun marqueur pour cette run. Lancez la lecture puis utilisez « + Marqueur »."
            )
        else:
            self._detail_label.setText(
                f"{len(markers)} marqueur(s) — cliquez sur un marqueur pour y sauter."
            )
        self.markers_changed.emit()

    def _selected_marker(self) -> Optional[Marker]:
        item = self._markers_list.currentItem()
        if item is None:
            return None
        marker_id = item.data(Qt.UserRole)
        return self._markers_by_id.get(marker_id)

    def _on_current_item_changed(
        self,
        current: Optional[QListWidgetItem],
        _previous: Optional[QListWidgetItem],
    ) -> None:
        marker = self._markers_by_id.get(current.data(Qt.UserRole)) if current else None
        has_marker = marker is not None
        self._edit_btn.setEnabled(has_marker)
        self._delete_btn.setEnabled(has_marker)
        if marker is None:
            return
        desc = marker.description if marker.description else "Aucune description."
        created = format_iso_datetime_for_display(marker.created_at)
        self._detail_label.setText(
            f"{marker.marker_type} à {format_seconds_precise(marker.time_seconds)}\n"
            f"{desc}\n"
            f"Créé le {created}"
        )

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        marker_id = item.data(Qt.UserRole)
        marker = self._markers_by_id.get(marker_id)
        if marker is not None:
            self.marker_selected_seek.emit(marker.time_seconds)

    def _on_add_clicked(self) -> None:
        if self._current_run is None or self._current_run.id is None:
            return
        current_time = self._get_current_time()
        dialog = _MarkerDialog(
            title=f"Nouveau marqueur — {self._current_run.display_title()}",
            initial_time=current_time,
            parent=self,
        )
        if dialog.exec() != QDialog.Accepted:
            return

        time_s, m_type, label, desc = dialog.values()
        try:
            created = self._marker_service.create_marker(
                run_id=self._current_run.id,
                time_seconds=time_s,
                marker_type=m_type,
                label=label,
                description=desc,
            )
        except (ValueError, LookupError) as exc:
            QMessageBox.warning(self, "Ajout impossible", str(exc))
            return

        # Si un filtre actif masque le type ajouté, repasser sur "Tous" sans double refresh
        active_filter = self._filter_combo.currentText()
        if active_filter != "Tous" and active_filter != created.marker_type:
            self._filter_combo.blockSignals(True)
            self._filter_combo.setCurrentText("Tous")
            self._filter_combo.blockSignals(False)
        self.refresh_markers(select_marker_id=created.id)

    def _on_edit_clicked(self) -> None:
        marker = self._selected_marker()
        if marker is None:
            return
        dialog = _MarkerDialog(
            title="Modifier le marqueur",
            initial_time=marker.time_seconds,
            initial_type=marker.marker_type,
            initial_label=marker.label,
            initial_description=marker.description,
            parent=self,
        )
        if dialog.exec() != QDialog.Accepted:
            return

        time_s, m_type, label, desc = dialog.values()
        marker.time_seconds = time_s
        marker.marker_type = m_type
        marker.label = label
        marker.description = desc
        try:
            self._marker_service.edit_marker(marker)
        except ValueError as exc:
            QMessageBox.warning(self, "Modification impossible", str(exc))
            return

        self.refresh_markers(select_marker_id=marker.id)

    def _on_delete_clicked(self) -> None:
        marker = self._selected_marker()
        if marker is None or marker.id is None:
            return

        reply = QMessageBox.question(
            self,
            "Supprimer le marqueur",
            f"Supprimer le marqueur « {marker.label} » ({marker.formatted_timecode()}) ?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        self._marker_service.remove_marker(marker.id)
        self.refresh_markers()
