"""Full-app, one-shot teacher celebration for completed curriculum parts."""
from __future__ import annotations

import math

from PySide6.QtCore import Property, QEasingCurve, QRectF, Qt, QPropertyAnimation, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QLinearGradient, QMouseEvent, QPainter, QPen, QPixmap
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
        self._animation.setDuration(2200)
        self._animation.setEasingCurve(QEasingCurve.Type.Linear)
        self._animation.setStartValue(0.0)
        self._animation.setKeyValueAt(0.20, 0.30)
        self._animation.setKeyValueAt(0.76, 0.72)
        self._animation.setEndValue(1.0)
        self._animation.finished.connect(self.dismiss)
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
        self.set_progress(0.52 if theme.reduce_motion_enabled() else 0.0)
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
        painter.fillRect(self.rect(), QColor("#000000"))

        teacher = get_teacher(self._teacher_id)
        accent = QColor("#19D8F2" if teacher.id == "mira" else "#287CFF")
        warm = QColor("#FFCF32" if teacher.id == "mira" else "#FF7A18")
        width = float(self.width())
        height = float(self.height())

        p = self._progress
        intro = min(1.0, p / 0.30)
        entry = self._ease_out_back(intro)
        exit_alpha = 1.0 if p <= 0.82 else max(0.0, (1.0 - p) / 0.18)
        pulse = math.sin(min(1.0, intro) * math.pi)
        if teacher.id == "mira":
            scale = 0.83 + 0.17 * entry + 0.025 * pulse
            offset_x = 0.0
            offset_y = height * 0.19 * (1.0 - entry)
        else:
            scale = 0.86 + 0.14 * entry + 0.04 * pulse
            offset_x = -width * 0.08 * (1.0 - entry)
            offset_y = height * 0.035 * (1.0 - entry)

        source_ratio = (
            self._portrait.width() / self._portrait.height()
            if not self._portrait.isNull() and self._portrait.height()
            else 0.62
        )
        image_height = min(height * 0.76, width * 0.64 / source_ratio) * scale
        image_width = image_height * source_ratio
        image_rect = QRectF(
            (width - image_width) * 0.5 + offset_x,
            (height - image_height) * 0.52 + offset_y,
            image_width,
            image_height,
        )
        painter.setOpacity(exit_alpha)
        if not self._portrait.isNull():
            painter.drawPixmap(image_rect, self._portrait, QRectF(self._portrait.rect()))

        painter.setOpacity(exit_alpha)
        field = QLinearGradient(0.0, height * 0.18, width, height * 0.82)
        field.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 10))
        field.setColorAt(0.52, QColor(0, 0, 0, 0))
        field.setColorAt(1.0, QColor(warm.red(), warm.green(), warm.blue(), 8))
        painter.fillRect(self.rect(), field)
        painter.setPen(QPen(QColor(255, 255, 255, 11), 1.0))
        for ratio in (0.18, 0.82):
            painter.drawLine(int(width * 0.08), int(height * ratio), int(width * 0.92), int(height * ratio))

        painter.setOpacity(exit_alpha)
        compact = width < 1050.0
        title_rect = QRectF(
            width * 0.07,
            height * 0.045 if compact else height * 0.07,
            width * (0.86 if compact else 0.40),
            56.0,
        )
        title = "COURSE QUEST / COMPLETE" if self._course_complete else f"PART {self._part:02d} / COMPLETE"
        draw_pixel_title(
            painter,
            title_rect,
            title,
            22,
            color="#F1F4F7",
        )
        painter.setPen(QColor(accent.red(), accent.green(), accent.blue(), 214))
        painter.drawLine(
            int(title_rect.left()), int(title_rect.bottom() + 5),
            int(title_rect.left() + min(190.0, width * 0.22)), int(title_rect.bottom() + 5),
        )
        painter.setPen(QColor(232, 237, 242, 190))
        font_family = theme.FONT_UI.split(",")[0].strip(' "')
        painter.setFont(QFont(font_family, 14))
        message = (
            "整套课程已经完成。现在你能用自己的证据复现这个项目。"
            if self._course_complete and teacher.id == "mira"
            else "路线完成。你把每个断点都变成了能亲手验证的步骤。"
            if self._course_complete
            else teacher.celebration_line
        )
        message_width = width * (0.86 if compact else 0.42)
        painter.drawText(
            QRectF(width * 0.07, title_rect.bottom() + 14, message_width, 46.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            f"{teacher.name.upper()}  ·  {message}",
        )
        painter.setOpacity(1.0)
        painter.end()
