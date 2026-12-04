"""Délégués de rendu personnalisés pour les listes de runs et de marqueurs."""

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from ..models import Marker, VideoRun


RUN_OBJECT_ROLE = Qt.UserRole + 1
MARKER_OBJECT_ROLE = Qt.UserRole + 1

MARKER_TYPE_COLORS = {
    "Split": "#6EE7B7",
    "Reset": "#FCA5A5",
    "Clip": "#93C5FD",
    "Effet": "#FCD34D",
    "Autre": "#D1D5DB",
}

_SELECTED_BG = QColor("#1D4ED8")
_HOVER_BG = QColor("#172A44")
_AVAILABLE_DOT = QColor("#22C55E")
_MISSING_DOT = QColor("#EF4444")
_PRIMARY_TEXT = QColor("#E5E7EB")
_SELECTED_TEXT = QColor("#FFFFFF")
_MUTED_TEXT = QColor("#94A3B8")
_SELECTED_MUTED = QColor("#DBEAFE")
_ACCENT_TEXT = QColor("#60A5FA")
_SELECTED_ACCENT = QColor("#BFDBFE")
_MISSING_TEXT = QColor("#FCA5A5")
_SELECTED_MISSING = QColor("#FEE2E2")


def _base_point_size(option: QStyleOptionViewItem) -> float:
    point_size = option.font.pointSizeF()
    return point_size if point_size > 0 else 10.0


def _draw_rounded_background(
    painter: QPainter,
    option: QStyleOptionViewItem,
    rect: QRect,
) -> None:
    selected = bool(option.state & QStyle.State_Selected)
    hovered = bool(option.state & QStyle.State_MouseOver)
    if selected:
        background = _SELECTED_BG
    elif hovered:
        background = _HOVER_BG
    else:
        return
    painter.setPen(Qt.NoPen)
    painter.setBrush(background)
    painter.drawRoundedRect(rect, 8, 8)


class RunItemDelegate(QStyledItemDelegate):
    """Affiche une run sur deux lignes avec un indicateur de disponibilité."""

    ROW_HEIGHT = 58

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        return QSize(220, self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        run = index.data(RUN_OBJECT_ROLE)
        if not isinstance(run, VideoRun):
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = option.rect.adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        _draw_rounded_background(painter, option, rect)

        painter.setPen(Qt.NoPen)
        painter.setBrush(_AVAILABLE_DOT if run.is_available else _MISSING_DOT)
        painter.drawEllipse(QRect(rect.left() + 12, rect.top() + 17, 8, 8))

        base_size = _base_point_size(option)

        title_font = QFont(option.font)
        title_font.setBold(True)
        title_font.setPointSizeF(base_size + 0.5)
        painter.setFont(title_font)
        painter.setPen(_SELECTED_TEXT if selected else _PRIMARY_TEXT)
        title_rect = QRect(rect.left() + 28, rect.top() + 8, rect.width() - 96, 20)
        title = painter.fontMetrics().elidedText(
            run.display_title(), Qt.ElideRight, title_rect.width()
        )
        painter.drawText(title_rect, Qt.AlignLeft | Qt.AlignVCenter, title)

        if run.is_available and run.last_position_seconds >= 1.0:
            time_font = QFont(option.font)
            time_font.setPointSizeF(base_size - 0.5)
            painter.setFont(time_font)
            painter.setPen(_SELECTED_ACCENT if selected else _ACCENT_TEXT)
            time_rect = QRect(rect.right() - 78, rect.top() + 8, 66, 20)
            painter.drawText(
                time_rect,
                Qt.AlignRight | Qt.AlignVCenter,
                run.formatted_last_position(),
            )

        subtitle_font = QFont(option.font)
        subtitle_font.setPointSizeF(base_size - 0.5)
        painter.setFont(subtitle_font)
        if run.is_available:
            details = [value for value in (run.category, run.status) if value]
            subtitle = " · ".join(details) if details else run.original_filename
            painter.setPen(_SELECTED_MUTED if selected else _MUTED_TEXT)
        else:
            subtitle = "Fichier introuvable — marqueurs conservés"
            painter.setPen(_SELECTED_MISSING if selected else _MISSING_TEXT)

        subtitle_rect = QRect(rect.left() + 28, rect.top() + 29, rect.width() - 40, 18)
        subtitle = painter.fontMetrics().elidedText(
            subtitle, Qt.ElideRight, subtitle_rect.width()
        )
        painter.drawText(subtitle_rect, Qt.AlignLeft | Qt.AlignVCenter, subtitle)
        painter.restore()


class MarkerItemDelegate(QStyledItemDelegate):
    """Affiche un marqueur avec timecode coloré, type, titre et description."""

    ROW_HEIGHT = 54

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        return QSize(220, self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        marker = index.data(MARKER_OBJECT_ROLE)
        if not isinstance(marker, Marker):
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = option.rect.adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        _draw_rounded_background(painter, option, rect)

        type_color = QColor(MARKER_TYPE_COLORS.get(marker.marker_type, "#D1D5DB"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(type_color)
        painter.drawRoundedRect(
            QRect(rect.left() + 8, rect.top() + 10, 3, rect.height() - 20), 1.5, 1.5
        )

        base_size = _base_point_size(option)

        time_font = QFont(option.font)
        time_font.setBold(True)
        time_font.setPointSizeF(base_size + 0.5)
        painter.setFont(time_font)
        painter.setPen(_SELECTED_TEXT if selected else type_color)
        time_rect = QRect(rect.left() + 18, rect.top() + 7, 72, 18)
        painter.drawText(
            time_rect,
            Qt.AlignLeft | Qt.AlignVCenter,
            marker.formatted_timecode(),
        )

        type_font = QFont(option.font)
        type_font.setBold(True)
        type_font.setPointSizeF(base_size - 0.5)
        painter.setFont(type_font)
        painter.setPen(type_color)
        type_rect = QRect(rect.left() + 94, rect.top() + 7, 58, 18)
        painter.drawText(
            type_rect,
            Qt.AlignLeft | Qt.AlignVCenter,
            marker.marker_type.upper(),
        )

        label_font = QFont(option.font)
        label_font.setBold(True)
        label_font.setPointSizeF(base_size + 0.5)
        painter.setFont(label_font)
        painter.setPen(_SELECTED_TEXT if selected else _PRIMARY_TEXT)
        label_rect = QRect(rect.left() + 152, rect.top() + 7, rect.width() - 160, 18)
        label = painter.fontMetrics().elidedText(
            marker.label, Qt.ElideRight, label_rect.width()
        )
        painter.drawText(label_rect, Qt.AlignLeft | Qt.AlignVCenter, label)

        description_font = QFont(option.font)
        description_font.setPointSizeF(base_size - 0.5)
        painter.setFont(description_font)
        painter.setPen(_SELECTED_MUTED if selected else _MUTED_TEXT)
        description_rect = QRect(rect.left() + 18, rect.top() + 28, rect.width() - 30, 16)
        description = marker.description or "Aucune description"
        description = painter.fontMetrics().elidedText(
            description, Qt.ElideRight, description_rect.width()
        )
        painter.drawText(description_rect, Qt.AlignLeft | Qt.AlignVCenter, description)
        painter.restore()
