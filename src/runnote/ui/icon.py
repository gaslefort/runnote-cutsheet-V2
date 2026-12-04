"""Générateur d'icône vectorielle multi-résolution pour RunNote & CutSheet."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def render_app_icon_pixmap(size: int = 256) -> QPixmap:
    """Dessine le logo RunNote & CutSheet (lecteur + timeline de marqueurs) à la taille demandée."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)

    s = float(size)
    margin = s * 0.05
    rect = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
    radius = s * 0.22

    # Fond sombre dégradé style GitHub Dark
    bg_grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    bg_grad.setColorAt(0.0, QColor("#161B22"))
    bg_grad.setColorAt(1.0, QColor("#0B111A"))
    painter.setBrush(bg_grad)
    painter.setPen(QPen(QColor("#30363D"), max(1.0, s * 0.035)))
    painter.drawRoundedRect(rect, radius, radius)

    # Triangle de lecture bleu-cyan centré dans la moitié supérieure
    play_path = QPainterPath()
    left_x = s * 0.34
    right_x = s * 0.72
    top_y = s * 0.22
    bot_y = s * 0.62
    mid_y = (top_y + bot_y) / 2.0
    play_path.moveTo(QPointF(left_x, top_y))
    play_path.lineTo(QPointF(right_x, mid_y))
    play_path.lineTo(QPointF(left_x, bot_y))
    play_path.closeSubpath()

    play_grad = QLinearGradient(QPointF(left_x, top_y), QPointF(right_x, bot_y))
    play_grad.setColorAt(0.0, QColor("#38BDF8"))
    play_grad.setColorAt(1.0, QColor("#1F6FEB"))
    painter.setBrush(play_grad)
    painter.setPen(Qt.NoPen)
    painter.drawPath(play_path)

    # Barre timeline + marqueurs de split/cut en bas du badge
    bar_x = s * 0.18
    bar_w = s * 0.64
    bar_y = s * 0.75
    bar_h = max(2.0, s * 0.065)
    painter.setBrush(QColor("#30363D"))
    painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), bar_h / 2, bar_h / 2)

    painter.setBrush(QColor("#F43F5E"))
    painter.drawRoundedRect(
        QRectF(bar_x, bar_y, bar_w * 0.56, bar_h), bar_h / 2, bar_h / 2
    )

    # Encoches de marqueurs sur la timeline
    tick_w = max(1.5, s * 0.055)
    tick_h = max(3.0, s * 0.13)
    tick_y = bar_y - (tick_h - bar_h) / 2
    painter.setBrush(QColor("#3FB950"))
    painter.drawRoundedRect(
        QRectF(bar_x + bar_w * 0.34, tick_y, tick_w, tick_h), tick_w / 2, tick_w / 2
    )
    painter.setBrush(QColor("#E3B341"))
    painter.drawRoundedRect(
        QRectF(bar_x + bar_w * 0.72, tick_y, tick_w, tick_h), tick_w / 2, tick_w / 2
    )

    painter.end()
    return pixmap


def build_app_icon() -> QIcon:
    """Construit un QIcon multi-tailles net pour la barre de titre et la barre des tâches."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_app_icon_pixmap(sz))
    return icon
