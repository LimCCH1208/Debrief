"""Full-app, one-shot quest completion sequence."""
from __future__ import annotations

import math

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPointF,
    QRectF,
    Qt,
    QPropertyAnimation,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from . import theme
from .pixel_title import draw_pixel_title


class QuestCelebrationOverlay(QWidget):
    """Celebrate verified learning progress, never a decorative character."""

    dismissed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._part = 1
        self._course_complete = False
        self._progress = 0.0
        self._animation = QPropertyAnimation(self, b"progress", self)
        self._animation.setDuration(2400)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.finished.connect(self.dismiss)
        self._reduced_motion_timer = QTimer(self)
        self._reduced_motion_timer.setSingleShot(True)
        self._reduced_motion_timer.timeout.connect(self.dismiss)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAccessibleName("课程关卡完成庆祝")
        self.hide()

    def get_progress(self) -> float:
        return self._progress

    def set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    progress = Property(float, get_progress, set_progress)

    def show_celebration(self, part: int, *, course_complete: bool = False) -> None:
        self._part = max(1, int(part))
        self._course_complete = bool(course_complete)
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        completion = "整套课程已完成" if self._course_complete else f"Part {self._part} 已完成"
        self.setAccessibleDescription(f"{completion}，知识路线和验证证据已归档")
        self._animation.stop()
        self._reduced_motion_timer.stop()
        self.set_progress(1.0 if theme.reduce_motion_enabled() else 0.0)
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if theme.reduce_motion_enabled():
            self._reduced_motion_timer.start(900)
        else:
            self._animation.start()

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        self._animation.stop()
        self._reduced_motion_timer.stop()
        self.hide()
        self.dismissed.emit()

    def uses_one_shot_motion(self) -> bool:
        return True

    def uses_continuous_motion(self) -> bool:
        return False

    def uses_knowledge_route_celebration(self) -> bool:
        return True

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.dismiss()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = float(self.width())
        height = float(self.height())
        p = self._progress
        reveal = max(0.0, min(1.0, p / 0.72))
        pulse = math.sin(min(1.0, p) * math.pi)
        cool = QColor("#7DC8E5")
        warm = QColor("#D8C27A")

        backdrop = QLinearGradient(0.0, 0.0, width, height)
        backdrop.setColorAt(0.0, QColor("#071014"))
        backdrop.setColorAt(0.52, QColor("#060A0D"))
        backdrop.setColorAt(1.0, QColor("#0B0A08"))
        painter.fillRect(self.rect(), backdrop)

        field = QRadialGradient(QPointF(width * 0.58, height * 0.42), max(width * 0.58, height * 0.8))
        field.setColorAt(0.0, QColor(cool.red(), cool.green(), cool.blue(), int(54 * reveal)))
        field.setColorAt(0.42, QColor(warm.red(), warm.green(), warm.blue(), int(18 * reveal)))
        field.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), field)

        origin = QPointF(width * 0.15, height * 0.74)
        terminal = QPointF(width * 0.78, height * 0.22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index in range(18):
            ratio = index / 17.0
            start = origin + QPointF(width * 0.03 * math.sin(index * 1.7), height * 0.025 * index)
            end = terminal + QPointF(width * 0.16 * math.sin(index * 0.83), height * 0.21 * math.cos(index * 1.11))
            path = QPainterPath(start)
            path.cubicTo(
                QPointF(width * (0.31 + ratio * 0.08), height * (0.72 - ratio * 0.32)),
                QPointF(width * (0.49 + ratio * 0.12), height * (0.22 + ratio * 0.24)),
                end,
            )
            path_progress = max(0.0, min(1.0, reveal * 1.25 - index * 0.018))
            tone = cool if index % 3 else warm
            path_pen = QPen(
                QColor(tone.red(), tone.green(), tone.blue(), int((24 + index % 5 * 6) * path_progress)),
                0.65 + (index % 4) * 0.12,
            )
            painter.strokePath(path, path_pen)
            if path_progress > 0.12:
                node = path.pointAtPercent(min(1.0, path_progress))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(tone.red(), tone.green(), tone.blue(), int(150 * path_progress)))
                size = 2.2 + (index % 3) + (1.8 * pulse if index == 17 else 0.0)
                painter.drawRect(QRectF(node.x() - size / 2, node.y() - size / 2, size, size))

        for index in range(26):
            seed = index + 1
            x = width * (0.12 + ((seed * 0.173 + p * 0.035) % 0.78))
            y = height * (0.12 + ((seed * 0.293) % 0.66))
            tone = warm if index % 5 == 0 else cool
            alpha = int((28 + index % 4 * 11) * reveal)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tone.red(), tone.green(), tone.blue(), alpha))
            radius = 0.8 + (index % 3) * 0.5
            painter.drawRect(QRectF(x - radius, y - radius, radius * 2, radius * 2))

        title_rect = QRectF(width * 0.075, height * 0.075, width * 0.7, 58)
        title = "COURSE QUEST / COMPLETE" if self._course_complete else f"PART {self._part:02d} / COMPLETE"
        draw_pixel_title(painter, title_rect, title, 26, color="#F1F4F7")
        draw_pixel_title(
            painter,
            QRectF(width * 0.075, title_rect.bottom() + 34, width * 0.42, height * 0.2),
            "ALL CLEAR" if self._course_complete else f"0{self._part}",
            56 if self._course_complete else 80,
            color="#DDE8ED",
        )

        font_family = theme.FONT_UI.split(",")[0].strip(' "')
        message = (
            "整套课程已经完成。你现在能从真实代码证据出发，独立解释并验证这个项目。"
            if self._course_complete
            else "这一段的理解、代码证据和练习验证已经连成一条完整路线。"
        )
        painter.setFont(QFont(font_family, 15))
        painter.setPen(QColor(232, 237, 242, 220))
        painter.drawText(
            QRectF(width * 0.075, height * 0.39, width * 0.39, height * 0.17),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            message,
        )

        rail_left = width * 0.075
        rail_right = width * 0.925
        rail_y = height * 0.89
        painter.setPen(QPen(QColor(198, 220, 229, 45), 1.0))
        painter.drawLine(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
        painter.setFont(QFont(font_family, 11))
        for index in range(1, 5):
            ratio = (index - 1) / 3.0
            x = rail_left + (rail_right - rail_left) * ratio
            complete = self._course_complete or index <= self._part
            tone = cool if complete else QColor("#718089")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tone.red(), tone.green(), tone.blue(), 220 if complete else 70))
            painter.drawRect(QRectF(x - 2.4, rail_y - 2.4, 4.8, 4.8))
            painter.setPen(QColor(220, 231, 236, 190 if complete else 82))
            painter.drawText(QRectF(x - 34, rail_y + 14, 68, 24), Qt.AlignmentFlag.AlignHCenter, f"PART {index:02d}")
        painter.end()
