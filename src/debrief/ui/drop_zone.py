"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _PixelLabel
from .project_intake_signal import ProjectIntakeSignal


_NODE_DIM = "#777F89"


class DropZone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(False)
        self.setStyleSheet("DropZone { background: transparent; }")
        self.setAccessibleName("项目接入空状态")
        self.setAccessibleDescription("把项目文件夹拖入窗口后，本地代码和 AI 开发痕迹会进入证据索引、复盘路径和练习固化")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(72, 58, 72, 58)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(18)

        eyebrow = _PixelLabel("LOCAL PROJECT / INTAKE", scale=2, color=_NODE_DIM)

        title = QLabel("把 AI 开发记忆接成复盘路线")
        title.setObjectName("projectIntakeTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"font-family: {theme.FONT_UI}; font-size: 30px; font-weight: 680; "
            f"color: {theme.FG}; background: transparent;"
        )

        hint = QLabel("拖入本地项目后，debrief 会读取代码证据与 AI 开发痕迹，整理知识负债、下一节课和可练习路径。")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMaximumWidth(680)
        hint.setStyleSheet(
            f"font-size: 14px; color: {theme.FG_DIM}; background: transparent; line-height: 150%;"
        )

        # Empty intake is deliberately static. Pointer hover remains interactive.
        self._signal = ProjectIntakeSignal(compact=True, active=False, show_copy=False)
        self._signal.setMaximumWidth(860)

        action = _PixelLabel("DRAG FOLDER TO START", scale=1, color=_NODE_DIM)

        layout.addStretch(2)
        layout.addWidget(eyebrow, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addSpacing(12)
        layout.addWidget(self._signal)
        layout.addWidget(action, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(3)

    def uses_source_ports(self) -> bool:
        return self._signal.uses_source_ports()

    def uses_black_field_coordinates(self) -> bool:
        return False

    def uses_micro_spark_field(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_intake_spatial_field(self) -> bool:
        return self._signal.uses_intake_spatial_field()

    def uses_source_calibration_gate(self) -> bool:
        return self._signal.uses_source_calibration_gate()

    def uses_intake_signal_lumen(self) -> bool:
        return self._signal.uses_black_field_lumen()

    def uses_quiet_project_intake_runway(self) -> bool:
        return self._signal.uses_quiet_project_intake_runway()

    def uses_system_chinese_title(self) -> bool:
        title = self.findChild(QLabel, "projectIntakeTitle")
        return bool(title and title.property("debriefPixelTitle") is not True)

    def uses_pixel_protocol_labels(self) -> bool:
        labels = {label.text() for label in self.findChildren(_PixelLabel)}
        return {"LOCAL PROJECT / INTAKE", "DRAG FOLDER TO START"}.issubset(labels)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic visual phase for UI audit screenshots."""
        self._signal.set_animation_phase(phase)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme.BG))
        painter.end()
        super().paintEvent(event)
