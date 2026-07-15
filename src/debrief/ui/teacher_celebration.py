"""Full-app, one-shot teacher celebration for completed curriculum parts."""
from __future__ import annotations

import math

from PySide6.QtCore import Property, QEasingCurve, QPointF, QRectF, Qt, QPropertyAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from ..engine.teacher_profiles import (
    get_teacher,
    teacher_asset_path,
)
from . import theme
from .pixel_title import draw_pixel_title


class TeacherCelebrationOverlay(QWidget):
    """A brief interrupt reserved for real part completion evidence."""

    dismissed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._teacher_id = "mira"
        self._part = 1
        self._course_complete = False
        self._progress = 0.0
        self._portrait = QPixmap()
        self._animation = QPropertyAnimation(self, b"progress", self)
        self._animation.setDuration(3100)
        self._animation.setEasingCurve(QEasingCurve.Type.Linear)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAccessibleName("导师 Part 完成庆祝")
        self.hide()

    def get_progress(self) -> float:
        return self._progress

    def set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    progress = Property(float, get_progress, set_progress)

    def show_celebration(
        self,
        teacher_id: str,
        part: int,
        *,
        course_complete: bool = False,
    ) -> None:
        teacher = get_teacher(teacher_id)
        self._teacher_id = teacher.id
        self._part = max(1, int(part))
        self._course_complete = bool(course_complete)
        self._portrait = QPixmap(str(teacher_asset_path(teacher.id)))
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        completion = "整套课程已完成" if self._course_complete else f"Part {self._part} 已完成"
        self.setAccessibleDescription(f"{completion}，{teacher.name} 正在给予学习鼓励")
        self._animation.stop()
        self.set_progress(1.0 if theme.reduce_motion_enabled() else 0.0)
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if not theme.reduce_motion_enabled():
            self._animation.start()

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        self._animation.stop()
        self.hide()
        self.dismissed.emit()

    def uses_one_shot_motion(self) -> bool:
        return True

    def uses_continuous_motion(self) -> bool:
        return False

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.dismiss()
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    @staticmethod
    def _ease_out_back(value: float) -> float:
        c1 = 1.70158
        c3 = c1 + 1.0
        x = value - 1.0
        return 1.0 + c3 * x * x * x + c1 * x * x

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        teacher = get_teacher(self._teacher_id)
        accent = QColor("#40CFF2" if teacher.id == "mira" else "#65A8FF")
        warm = QColor("#F5C451" if teacher.id == "mira" else "#FF9A4B")
        width = float(self.width())
        height = float(self.height())
        compact = width < 1050.0

        p = self._progress
        intro = max(0.0, min(1.0, (p - 0.06) / 0.46))
        entry = self._ease_out_back(intro)
        field_reveal = min(1.0, p / 0.72)
        pulse = math.sin(min(1.0, p / 0.78) * math.pi)

        backdrop = QLinearGradient(0.0, 0.0, width, height)
        backdrop.setColorAt(0.0, QColor("#071116"))
        backdrop.setColorAt(0.46, QColor("#060B0F"))
        backdrop.setColorAt(1.0, QColor("#100D0B" if teacher.id == "mira" else "#080B12"))
        painter.fillRect(self.rect(), backdrop)

        cool_field = QRadialGradient(
            QPointF(width * 0.64, height * 0.46),
            max(width * 0.58, height * 0.82),
        )
        cool_field.setColorAt(
            0.0,
            QColor(accent.red(), accent.green(), accent.blue(), int(66 * field_reveal)),
        )
        cool_field.setColorAt(
            0.34,
            QColor(accent.red(), accent.green(), accent.blue(), int(24 * field_reveal)),
        )
        cool_field.setColorAt(1.0, QColor(1, 5, 8, 0))
        painter.fillRect(self.rect(), cool_field)

        warm_field = QRadialGradient(
            QPointF(width * 0.69, height * 0.72),
            max(width * 0.38, height * 0.55),
        )
        warm_field.setColorAt(
            0.0,
            QColor(warm.red(), warm.green(), warm.blue(), int(42 * field_reveal)),
        )
        warm_field.setColorAt(1.0, QColor(warm.red(), warm.green(), warm.blue(), 0))
        painter.fillRect(self.rect(), warm_field)

        # One short-lived route field gives the completion moment depth without
        # leaving a continuous animation running behind the application.
        route_alpha = int(30 + 34 * field_reveal)
        for index in range(6):
            y = height * (0.22 + index * 0.105)
            path = QPainterPath(QPointF(width * 0.04, y))
            path.cubicTo(
                width * 0.27,
                y + math.sin(index * 1.7) * height * 0.055,
                width * 0.47,
                y - height * (0.10 + index * 0.006),
                width * (0.68 + 0.045 * field_reveal),
                y + math.cos(index * 1.3) * height * 0.035,
            )
            path.cubicTo(
                width * 0.82,
                y + height * 0.06,
                width * 0.91,
                y - height * 0.025,
                width * 0.97,
                y + height * 0.018,
            )
            color = accent if index % 2 == 0 else warm
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), route_alpha), 1.0))
            painter.drawPath(path)

        for index in range(18):
            seed = float(index + 1)
            x = width * (0.10 + ((seed * 0.173 + field_reveal * 0.04) % 0.82))
            y = height * (0.17 + ((seed * 0.293) % 0.64))
            radius = 0.9 + (index % 3) * 0.55
            color = accent if index % 4 else warm
            alpha = int((34 + (index % 5) * 9) * field_reveal)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color.red(), color.green(), color.blue(), alpha))
            painter.drawEllipse(QPointF(x, y), radius, radius)

        sweep = max(0.0, min(1.0, (p - 0.14) / 0.56))
        if 0.0 < sweep < 1.0:
            sweep_x = width * (-0.12 + 1.24 * sweep)
            sweep_width = max(150.0, width * 0.18)
            sweep_light = QLinearGradient(sweep_x - sweep_width, 0.0, sweep_x + sweep_width, 0.0)
            sweep_light.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            sweep_light.setColorAt(0.42, QColor(accent.red(), accent.green(), accent.blue(), 16))
            sweep_light.setColorAt(0.5, QColor(235, 248, 252, 34))
            sweep_light.setColorAt(0.58, QColor(warm.red(), warm.green(), warm.blue(), 13))
            sweep_light.setColorAt(1.0, QColor(warm.red(), warm.green(), warm.blue(), 0))
            painter.fillRect(self.rect(), sweep_light)

        if teacher.id == "mira":
            scale = 0.78 + 0.22 * entry + 0.022 * pulse
            offset_x = width * 0.13 * (1.0 - entry)
            offset_y = height * 0.26 * (1.0 - entry)
        else:
            scale = 0.80 + 0.20 * entry + 0.025 * pulse
            offset_x = width * 0.15 * (1.0 - entry)
            offset_y = height * 0.20 * (1.0 - entry)

        source_ratio = (
            self._portrait.width() / self._portrait.height()
            if not self._portrait.isNull() and self._portrait.height()
            else 0.62
        )
        image_height = min(height * 0.96, width * 0.59 / source_ratio) * scale
        image_width = image_height * source_ratio
        image_rect = QRectF(
            width * (0.78 if compact else 0.70) - image_width * 0.5 + offset_x,
            height * 0.985 - image_height + offset_y,
            image_width,
            image_height,
        )
        painter.setOpacity(0.04 + 0.96 * min(1.0, intro * 1.15))
        if not self._portrait.isNull():
            painter.drawPixmap(image_rect, self._portrait, QRectF(self._portrait.rect()))

        painter.setOpacity(1.0)
        font_family = theme.FONT_UI.split(",")[0].strip(' "')
        footer = QLinearGradient(0.0, height * 0.76, 0.0, height)
        footer.setColorAt(0.0, QColor(4, 9, 12, 0))
        footer.setColorAt(0.58, QColor(4, 9, 12, 196))
        footer.setColorAt(1.0, QColor(4, 9, 12, 248))
        painter.fillRect(QRectF(0.0, height * 0.75, width, height * 0.25), footer)

        rail_left = width * 0.075
        rail_right = width * 0.925
        rail_y = height * 0.89
        painter.setPen(QPen(QColor(198, 220, 229, 45), 1.0))
        painter.drawLine(int(rail_left), int(rail_y), int(rail_right), int(rail_y))
        painter.setFont(QFont(font_family, 11))
        for index in range(1, 5):
            ratio = (index - 1) / 3.0
            x = rail_left + (rail_right - rail_left) * ratio
            complete = self._course_complete or index <= self._part
            node_color = accent if complete else QColor("#718089")
            halo = 8.0 + 3.0 * pulse if complete and index == self._part else 7.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(node_color.red(), node_color.green(), node_color.blue(), 34 if complete else 12))
            painter.drawEllipse(QPointF(x, rail_y), halo, halo)
            painter.setBrush(QColor(node_color.red(), node_color.green(), node_color.blue(), 224 if complete else 80))
            painter.drawEllipse(QPointF(x, rail_y), 2.6, 2.6)
            painter.setPen(QColor(220, 231, 236, 190 if complete else 82))
            painter.drawText(
                QRectF(x - 34.0, rail_y + 14.0, 68.0, 24.0),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                f"PART {index:02d}",
            )

        title_rect = QRectF(
            width * 0.075,
            height * 0.07,
            width * (0.84 if compact else 0.38),
            56.0,
        )
        title = "COURSE QUEST / COMPLETE" if self._course_complete else f"PART {self._part:02d} / COMPLETE"
        draw_pixel_title(painter, title_rect, title, 25, color="#F1F4F7")
        painter.setPen(QColor(accent.red(), accent.green(), accent.blue(), 214))
        painter.drawLine(
            int(title_rect.left()), int(title_rect.bottom() + 5),
            int(title_rect.left() + min(190.0, width * 0.22)), int(title_rect.bottom() + 5),
        )
        part_rect = QRectF(width * 0.075, title_rect.bottom() + 28, width * 0.38, height * 0.22)
        draw_pixel_title(
            painter,
            part_rect,
            "ALL CLEAR" if self._course_complete else f"0{self._part}",
            54 if self._course_complete else 78,
            color="#DDE8ED",
        )

        painter.setPen(QColor(232, 237, 242, 218))
        painter.setFont(QFont(font_family, 15))
        message = (
            "整套课程已经完成。现在你能用自己的证据复现这个项目。"
            if self._course_complete and teacher.id == "mira"
            else "路线完成。你把每个断点都变成了能亲手验证的步骤。"
            if self._course_complete
            else teacher.celebration_line
        )
        message_width = width * (0.42 if compact else 0.36)
        painter.drawText(
            QRectF(width * 0.075, height * 0.39, message_width, height * 0.18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            f"{teacher.name.upper()}\n\n{message}",
        )
        painter.setOpacity(1.0)
        painter.end()
