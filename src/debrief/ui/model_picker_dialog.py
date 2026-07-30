"""Provider-aware model selection page."""
from __future__ import annotations

from dataclasses import asdict
from threading import Event
from typing import Callable

from PySide6.QtCore import (
    QObject,
    QPointF,
    QRunnable,
    QRectF,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStyle,
    QStyleOptionButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)
from ..core.model_catalog import (
    PROVIDERS,
    DiscoveryResult,
    ModelCatalog,
    ModelDiscoveryError,
    ModelOption,
    detect_provider,
    provider_connection_name,
    provider_model_name,
    resolve_provider,
    routing_model_name,
    validate_api_base,
)
from . import theme
from .agent_discovery_view import _PixelLabel


class _ConsentCheckBox(QCheckBox):
    """Keep the quiet checkbox treatment while making consent unmistakable."""

    def _checkmark_points(self) -> tuple[QPointF, QPointF, QPointF] | None:
        if not self.isChecked():
            return None
        option = QStyleOptionButton()
        self.initStyleOption(option)
        rect = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator,
            option,
            self,
        )
        return (
            QPointF(rect.left() + rect.width() * 0.25, rect.top() + rect.height() * 0.52),
            QPointF(rect.left() + rect.width() * 0.43, rect.top() + rect.height() * 0.70),
            QPointF(rect.left() + rect.width() * 0.76, rect.top() + rect.height() * 0.33),
        )

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        points = self._checkmark_points()
        if points is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(theme.BG_DEEPEST), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])
        painter.end()


class _DiscoverySignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)


class _DiscoveryTask(QRunnable):
    def __init__(
        self,
        catalog_factory: Callable[[], ModelCatalog],
        provider_id: str,
        api_base: str,
        api_key: str,
        consent_scope: str,
    ):
        super().__init__()
        self.signals = _DiscoverySignals()
        self._catalog_factory = catalog_factory
        self._provider_id = provider_id
        self._api_base = api_base
        self._api_key = api_key
        self._consent_scope = consent_scope
        self._stop_requested = Event()

    def request_stop(self) -> None:
        self._stop_requested.set()

    @Slot()
    def run(self) -> None:
        try:
            result = self._catalog_factory().discover(
                self._provider_id,
                self._api_base,
                self._api_key,
                consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
                consent_scope=self._consent_scope,
                cancelled=self._stop_requested.is_set,
            )
        except ModelDiscoveryError as exc:
            self.signals.failed.emit(str(exc))
        except Exception:
            self.signals.failed.emit("读取模型失败，请检查服务地址和网络")
        else:
            self.signals.succeeded.emit(result)


class _PickerField(QLineEdit):
    def __init__(self, value: str = "", *, secret: bool = False, parent=None):
        super().__init__(value, parent)
        if secret:
            self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setMinimumHeight(38)
        self.setStyleSheet(
            f"QLineEdit {{ color: {theme.FG}; background: transparent; border: none; "
            f"border-bottom: 1px solid {theme.BORDER}; padding: 7px 2px; "
            f"font-family: {theme.FONT_MONO}; font-size: 12px; }}"
            f"QLineEdit:focus {{ border-bottom-color: {theme.FOCUS_RING}; }}"
        )


class _PickerCommand(QPushButton):
    def __init__(self, text: str, *, primary: bool = False, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)
        tone = theme.FG if primary else theme.FG_DIM
        self.setStyleSheet(
            f"QPushButton {{ color: {tone}; background: transparent; border: none; "
            f"border-bottom: 1px solid {theme.BORDER}; padding: 7px 10px; "
            f"font-size: 12px; font-weight: 650; text-align: left; }}"
            f"QPushButton:hover, QPushButton:focus {{ color: {theme.FG}; "
            f"border-bottom-color: {theme.FOCUS_RING}; }}"
            f"QPushButton:disabled {{ color: {theme.FG_FAINT}; border-bottom-color: {theme.BORDER}; }}"
        )


class _ProviderRouteRail(QFrame):
    """Small live route: provider -> endpoint -> model catalog."""

    _LABELS = ("来源", "接口", "模型")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "idle"
        self._provider = "等待来源"
        self._phase = 0.0
        self.setFixedHeight(50)
        self.setAccessibleName("模型服务连接路线")
        self.setStyleSheet("background: transparent; border: none;")
        self._timer = QTimer(self)
        self._timer.setInterval(90)
        self._timer.timeout.connect(self._advance_phase)

    def uses_live_provider_route(self) -> bool:
        return True

    def uses_single_low_power_pulse(self) -> bool:
        return True

    def route_snapshot(self) -> dict[str, object]:
        return {
            "state": self._state,
            "provider": self._provider,
            "nodes": self._node_states(),
        }

    def set_route(self, state: str, provider: str = "") -> None:
        self._state = state if state in {"idle", "scanning", "ready", "error"} else "idle"
        if provider:
            self._provider = provider
        should_pulse = self._state == "scanning" and not theme.reduce_motion_enabled()
        if should_pulse and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
        state_name = {
            "idle": "等待连接",
            "scanning": "正在读取模型",
            "ready": "模型路线已连接",
            "error": "连接未完成",
        }[self._state]
        self.setAccessibleDescription(f"{self._provider}，{state_name}")
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._state == "scanning" and not theme.reduce_motion_enabled():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        self._phase = (self._phase + 0.06) % 1.0
        self.update()

    def _node_states(self) -> list[str]:
        if self._state == "ready":
            return ["complete", "complete", "complete"]
        if self._state == "scanning":
            return ["complete", "active", "pending"]
        if self._state == "error":
            return ["complete", "attention", "pending"]
        return ["active", "pending", "pending"]

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 4, -2, -3)
        xs = [rect.left() + rect.width() * ratio for ratio in (0.04, 0.50, 0.96)]
        y = rect.top() + 22
        states = self._node_states()

        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.7))
        painter.drawLine(QPointF(xs[0], y), QPointF(xs[-1], y))
        completed_to = 2 if self._state == "ready" else 1 if self._state in {"scanning", "error"} else 0
        if completed_to:
            painter.setPen(QPen(QColor(169, 224, 247, 100), 0.9))
            painter.drawLine(QPointF(xs[0], y), QPointF(xs[completed_to], y))

        label_font = QFont()
        label_font.setFamilies(list(theme.FONT_MONO_FAMILIES))
        label_font.setPixelSize(8)
        painter.setFont(label_font)
        for index, (x, label, state) in enumerate(zip(xs, self._LABELS, states)):
            alpha = 190 if state == "complete" else 220 if state in {"active", "attention"} else 70
            color = QColor(174, 230, 255, alpha) if state in {"active", "complete"} else QColor(210, 218, 222, alpha)
            radius = 2.3 if state in {"active", "attention"} else 1.8
            if self._state == "scanning" and index == 1 and not theme.reduce_motion_enabled():
                radius += 0.8 * (1.0 - abs(self._phase * 2.0 - 1.0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(QRectF(x - radius, y - radius, radius * 2, radius * 2))
            painter.setPen(QColor(190, 198, 202, 130 if state != "pending" else 60))
            alignment = Qt.AlignmentFlag.AlignLeft if index == 0 else Qt.AlignmentFlag.AlignRight if index == 2 else Qt.AlignmentFlag.AlignHCenter
            width = 70
            left = x - width / 2
            if index == 0:
                left = x
            elif index == 2:
                left = x - width
            painter.drawText(QRectF(left, y + 8, width, 16), alignment, label)

        painter.setPen(QColor(174, 230, 255, 105))
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 12), Qt.AlignmentFlag.AlignRight, self._provider)
        painter.end()


class ModelPickerDialog(QDialog):
    """Select a recap model from an official API or OpenAI-compatible relay."""

    _PROVIDER_ROWS = (
        ("auto", "自动识别"),
        ("relay", "自定义中转站"),
        ("openai", "OpenAI 官方"),
        ("anthropic", "Claude 官方"),
        ("gemini", "Gemini 官方"),
        ("deepseek", "DeepSeek 官方"),
    )

    def __init__(
        self,
        values: dict,
        parent=None,
        *,
        catalog_factory: Callable[[], ModelCatalog] = ModelCatalog,
    ):
        super().__init__(parent)
        self.setWindowTitle("选择复盘大模型")
        self.setObjectName("ModelPickerDialog")
        self.setModal(True)
        self.setMinimumSize(760, 640)
        self.resize(980, 720)
        self.setAccessibleName("选择复盘大模型")
        self.setStyleSheet(
            f"QDialog#ModelPickerDialog {{ background: {theme.WORKSPACE_BG}; color: {theme.FG}; }}"
        )
        self._catalog_factory = catalog_factory
        self._tasks: list[_DiscoveryTask] = []
        self._discovery_serial = 0
        self._active_discovery_serial: int | None = None
        self._models: list[ModelOption] = []
        self._resolved_provider = ""
        self._active_provider_id: str | None = None
        self._verified_catalog_signature: tuple[str, str, str] | None = None
        self._saved_official_signature: tuple[str, str, str] | None = None
        self._initial_model = str(values.get("model") or "").strip()
        try:
            self._initial_model_max_output_tokens = max(
                0,
                int(values.get("model_max_output_tokens", 0) or 0),
            )
        except (TypeError, ValueError):
            self._initial_model_max_output_tokens = 0
        self._saved_consent_version = int(
            values.get("remote_data_consent_version", 0) or 0
        )
        self._saved_consent_scope = str(
            values.get("remote_data_consent_scope", "") or ""
        )
        self._last_api_base = str(values.get("api_base") or "").strip().rstrip("/")
        self._credential_recovery_message = str(
            values.get("api_key_recovery_message", "") or ""
        ).strip()
        return_context = str(values.get("return_context") or "course")
        self._return_target = {
            "course": "当前课程",
            "code_replay": "当前代码复盘",
        }.get(return_context, "当前页面")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 26, 32, 24)
        root.setSpacing(8)

        header = QVBoxLayout()
        header.setSpacing(8)
        header.addWidget(_PixelLabel("MODEL ROUTER", scale=3, color=theme.FG))
        title = QLabel("选择复盘大模型")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 24px; font-weight: 680; background: transparent;"
        )
        header.addWidget(title)
        subtitle = QLabel("连接官方 API 或中转站。密钥只保存在本机，项目内容仅在你确认后发送。")
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px; background: transparent;")
        header.addWidget(subtitle)
        root.addLayout(header)

        self._route = _ProviderRouteRail()
        root.addWidget(self._route)

        self._recovery_band = QFrame()
        self._recovery_band.setObjectName("CredentialRecoveryBand")
        self._recovery_band.setAccessibleName("模型密钥需要重新验证")
        self._recovery_band.setStyleSheet(
            f"QFrame#CredentialRecoveryBand {{ background: {theme.BG_HOVER}; "
            f"border-top: 1px solid {theme.BORDER_HOT}; "
            f"border-bottom: 1px solid {theme.BORDER}; }}"
        )
        recovery_layout = QHBoxLayout(self._recovery_band)
        recovery_layout.setContentsMargins(12, 10, 12, 10)
        recovery_layout.setSpacing(18)
        recovery_layout.addWidget(
            _PixelLabel("KEY RECOVERY", scale=1, color=theme.FOCUS_RING),
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        self._recovery_text = QLabel(self._credential_recovery_message)
        self._recovery_text.setWordWrap(True)
        self._recovery_text.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; line-height: 145%; "
            "background: transparent;"
        )
        self._recovery_text.setAccessibleName("模型密钥恢复说明")
        recovery_layout.addWidget(self._recovery_text, 1)
        self._recovery_band.setVisible(bool(self._credential_recovery_message))
        root.addWidget(self._recovery_band)

        body = QHBoxLayout()
        body.setSpacing(22)

        connection = QVBoxLayout()
        connection.setSpacing(7)
        connection.addWidget(self._section_label("连接来源", "PROVIDER / ENDPOINT / KEY"))

        self._provider = QComboBox()
        self._provider.setAccessibleName("模型服务来源")
        for provider_id, label in self._PROVIDER_ROWS:
            self._provider.addItem(label, provider_id)
        self._provider.setMinimumHeight(38)
        self._provider.setStyleSheet(
            f"QComboBox {{ color: {theme.FG}; background: transparent; border: none; "
            f"border-bottom: 1px solid {theme.BORDER}; padding: 7px 2px; font-size: 12px; }}"
            f"QComboBox:focus {{ border-bottom-color: {theme.FOCUS_RING}; }}"
            f"QComboBox QAbstractItemView {{ background: {theme.BG_OVERLAY}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER}; selection-background-color: {theme.BG_HOVER}; }}"
        )
        connection.addWidget(self._field_label("服务类型"))
        connection.addWidget(self._provider)
        connection.addSpacing(2)

        self._api_base = _PickerField(str(values.get("api_base") or ""))
        self._api_base.setAccessibleName("API Base")
        self._api_base.setPlaceholderText("选择官方服务后自动填写，或输入你的中转站地址")
        self._api_base.textChanged.connect(self._endpoint_changed)
        connection.addWidget(self._field_label("API Base"))
        connection.addWidget(self._api_base)
        connection.addSpacing(2)

        self._api_key = _PickerField(str(values.get("api_key") or ""), secret=True)
        self._api_key.setAccessibleName("API Key")
        self._api_key.textChanged.connect(self._credential_changed)
        connection.addWidget(self._field_label("API Key"))
        connection.addWidget(self._api_key)

        self._provider_note = QLabel()
        self._provider_note.setWordWrap(True)
        self._provider_note.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; line-height: 145%; background: transparent;"
        )
        connection.addWidget(self._provider_note)

        self._scan = _PickerCommand("读取可用模型  →", primary=True)
        self._scan.setAccessibleName("连接并读取可用模型")
        self._scan.clicked.connect(self._on_scan_clicked)
        connection.addWidget(self._scan)

        self._status = QLabel("等待连接")
        self._status.setWordWrap(True)
        self._status.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
        connection.addWidget(self._status)
        connection.addStretch(1)

        left = QWidget()
        left.setLayout(connection)
        left.setMinimumWidth(275)
        body.addWidget(left, 4)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setStyleSheet(f"color: {theme.BORDER}; background: transparent;")
        body.addWidget(separator)

        models = QVBoxLayout()
        models.setSpacing(8)
        models.addWidget(self._section_label("可用模型", "LIVE MODEL CATALOG"))
        self._search = _PickerField()
        self._search.setPlaceholderText("筛选模型")
        self._search.setAccessibleName("筛选模型")
        self._search.textChanged.connect(self._filter_models)
        models.addWidget(self._search)

        self._catalog_empty = QWidget()
        self._catalog_empty.setAccessibleName("模型目录尚未读取")
        empty_layout = QVBoxLayout(self._catalog_empty)
        empty_layout.setContentsMargins(10, 12, 10, 12)
        empty_layout.addStretch(1)
        self._catalog_empty_title = QLabel("连接模型服务")
        self._catalog_empty_title.setStyleSheet(
            f"color: {theme.FG}; font-size: 16px; font-weight: 680; background: transparent;"
        )
        empty_layout.addWidget(self._catalog_empty_title)
        self._catalog_empty_detail = QLabel()
        self._catalog_empty_detail.setWordWrap(True)
        self._catalog_empty_detail.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 150%; background: transparent;"
        )
        empty_layout.addWidget(self._catalog_empty_detail)
        empty_layout.addStretch(2)

        self._model_list = QListWidget()
        self._model_list.setAccessibleName("服务返回的可用模型")
        self._model_list.setAccessibleDescription("连接服务后，这里会显示可用模型")
        self._model_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._model_list.setSpacing(0)
        self._model_list.setWordWrap(True)
        self._model_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self._model_list.setStyleSheet(
            f"QListWidget {{ color: {theme.FG}; background: transparent; border: none; "
            "outline: none; font-size: 12px; }"
            f"QListWidget::item {{ border-bottom: 1px solid {theme.BORDER}; padding: 10px 4px; }}"
            f"QListWidget::item:selected {{ color: {theme.FG}; background: {theme.BG_HOVER}; "
            f"border-bottom-color: {theme.FOCUS_RING}; }}"
            f"QListWidget::item:hover {{ background: {theme.BG_HOVER}; }}"
            f"QScrollBar:vertical {{ background: transparent; width: 4px; margin: 0; }}"
            "QScrollBar::handle:vertical { background: rgba(140,183,210,72); min-height: 28px; }"
            f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}"
            f"QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )
        self._model_list.currentItemChanged.connect(self._select_list_item)
        self._catalog_stack = QStackedWidget()
        self._catalog_stack.setStyleSheet("background: transparent; border: none;")
        self._catalog_stack.addWidget(self._catalog_empty)
        self._catalog_stack.addWidget(self._model_list)
        models.addWidget(self._catalog_stack, 1)

        models.addWidget(self._field_label("模型 ID（也可手动填写）"))
        self._manual_model = _PickerField(
            provider_model_name(
                str(values.get("provider") or "auto"),
                str(values.get("api_base") or ""),
                str(values.get("model") or ""),
            )
        )
        self._manual_model.setAccessibleName("选中的模型 ID")
        self._manual_model.setPlaceholderText("连接后选择，或填写服务返回的模型名称")
        self._manual_model.textChanged.connect(self._sync_use_state)
        models.addWidget(self._manual_model)

        right = QWidget()
        right.setLayout(models)
        body.addWidget(right, 6)
        root.addLayout(body, 1)

        privacy = QVBoxLayout()
        privacy.setSpacing(6)
        self._privacy_note = QLabel()
        self._privacy_note.setWordWrap(True)
        self._privacy_note.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 150%; "
            "background: transparent;"
        )
        privacy.addWidget(self._privacy_note)
        self._privacy_consent = _ConsentCheckBox(
            "我同意将 API Key 与上述必要内容发送到当前服务"
        )
        self._privacy_consent.setAccessibleName(
            "允许向当前模型服务发送 API Key 与复盘所需内容"
        )
        self._privacy_consent.setMinimumHeight(24)
        self._privacy_consent.setStyleSheet(
            f"QCheckBox {{ color: {theme.FG}; font-size: 13px; spacing: 10px; }}"
            f"QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {theme.BORDER_HOT}; }}"
            f"QCheckBox::indicator:checked {{ background: {theme.FOCUS_RING}; border-color: {theme.FOCUS_RING}; }}"
        )
        self._privacy_consent.toggled.connect(self._sync_use_state)
        privacy.addWidget(self._privacy_consent)
        root.addLayout(privacy)

        actions = QHBoxLayout()
        actions.addStretch(1)
        cancel = _PickerCommand("取消")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self._use = _PickerCommand("使用这个模型  →", primary=True)
        self._use.setAccessibleName("使用选中的复盘模型")
        self._use.clicked.connect(self._accept_selection)
        actions.addWidget(self._use)
        root.addLayout(actions)

        QWidget.setTabOrder(self._provider, self._api_base)
        QWidget.setTabOrder(self._api_base, self._api_key)
        QWidget.setTabOrder(self._api_key, self._scan)
        QWidget.setTabOrder(self._scan, self._search)
        QWidget.setTabOrder(self._search, self._model_list)
        QWidget.setTabOrder(self._model_list, self._manual_model)
        QWidget.setTabOrder(self._manual_model, self._privacy_consent)
        QWidget.setTabOrder(self._privacy_consent, cancel)
        QWidget.setTabOrder(cancel, self._use)

        selected_provider = str(values.get("provider") or "auto")
        provider_index = self._provider.findData(selected_provider)
        self._provider.setCurrentIndex(provider_index if provider_index >= 0 else 0)
        self._provider.currentIndexChanged.connect(self._provider_changed)
        self._provider_changed()
        resumes_saved_route = bool(
            self._initial_model
            and self._last_api_base
            and not self._api_key.text().strip()
        )
        if resumes_saved_route:
            recovering = bool(self._credential_recovery_message)
            self._api_key.setPlaceholderText(
                f"重新输入 API Key 继续{self._return_target}"
                if recovering
                else f"输入 API Key 继续{self._return_target}"
            )
            self._status.setText(
                "等待重新输入 API Key" if recovering else "等待输入 API Key"
            )
            self._set_catalog_state("needs_key")
        else:
            self._set_catalog_state("idle")
        if (
            self._initial_model
            and self._api_key.text().strip()
            and self._requires_verified_official_catalog()
        ):
            self._saved_official_signature = self._current_connection_signature()
        self._sync_use_state()
        focus_target = self._api_key if resumes_saved_route else self._provider
        focus_target.setFocus(Qt.FocusReason.OtherFocusReason)

    def uses_provider_model_discovery(self) -> bool:
        return True

    def uses_relay_auto_detection(self) -> bool:
        return True

    def uses_official_provider_protocols(self) -> bool:
        return True

    def selected_values(self) -> dict[str, object]:
        provider_id = self._resolved_provider or self._current_provider_id()
        if provider_id == "auto":
            provider_id = detect_provider(self._api_base.text())
        api_base = validate_api_base(self._api_base.text(), allow_empty=True)
        model_id = self._manual_model.text().strip()
        routing_model = (
            routing_model_name(provider_id, api_base, model_id)
            if model_id
            else ""
        )
        model_max_output_tokens = 0
        for option in self._models:
            if option.model_id == model_id or option.routing_model == routing_model:
                model_max_output_tokens = int(option.max_output_tokens or 0)
                break
        if (
            not model_max_output_tokens
            and routing_model == self._initial_model
        ):
            model_max_output_tokens = self._initial_model_max_output_tokens
        return {
            "provider": provider_id,
            "model": routing_model,
            "api_base": api_base,
            "api_key": self._api_key.text().strip(),
            "model_max_output_tokens": model_max_output_tokens,
            "remote_data_consent_version": (
                CURRENT_REMOTE_DATA_CONSENT_VERSION
                if self._privacy_consent.isChecked()
                else 0
            ),
            "remote_data_consent_scope": (
                self._current_consent_scope()
                if self._privacy_consent.isChecked()
                else ""
            ),
        }

    def _current_provider_id(self) -> str:
        return str(self._provider.currentData() or "auto")

    def _connection_label(self) -> str:
        try:
            return provider_connection_name(
                self._resolved_provider or self._current_provider_id(),
                self._api_base.text(),
            )
        except ModelDiscoveryError:
            return self._provider.currentText()

    def _sync_provider_note(self) -> None:
        provider_id = self._current_provider_id()
        current_base = self._api_base.text().strip()
        if provider_id == "auto":
            if current_base:
                spec = resolve_provider("auto", current_base)
                self._provider_note.setText(
                    f"将根据域名自动识别；当前判断为 {spec.label}，协议为 {spec.protocol}。"
                )
            else:
                self._provider_note.setText(
                    "请选择官方服务，或填写你自己的中转站 API Base；debrief 不会默认连接任何服务。"
                )
            return
        if provider_id == "relay":
            self._provider_note.setText(
                "按 OpenAI 兼容协议读取 /models；若中转站未开放该接口，可手动填写模型。"
            )
            return
        spec = PROVIDERS[provider_id]
        if current_base.rstrip("/") == spec.default_base.rstrip("/"):
            self._provider_note.setText(
                f"官方直连 · {spec.protocol} 协议 · 实时读取当前 Key 可用模型。"
            )
        else:
            self._provider_note.setText(
                f"{spec.protocol} 协议 · 自定义服务地址 · 实时读取当前 Key 可用模型。"
            )

    def _provider_changed(self) -> None:
        provider_id = self._current_provider_id()
        provider_switched = (
            self._active_provider_id is not None
            and self._active_provider_id != provider_id
        )
        if provider_switched:
            self._verified_catalog_signature = None
            self._saved_official_signature = None
            self._api_key.clear()
            self._manual_model.clear()
            self._models.clear()
            self._clear_model_list()
            self._sync_model_list_focus()
            self._search.clear()
            self._resolved_provider = ""
        self._active_provider_id = provider_id
        current_base = self._api_base.text().strip()
        if (
            provider_switched
            and provider_id == "relay"
            and current_base
            and detect_provider(current_base) != "relay"
        ):
            self._api_base.clear()
            current_base = ""
        if provider_id in PROVIDERS and provider_id != "relay":
            current_kind = detect_provider(current_base)
            if not current_base or current_kind != provider_id:
                self._api_base.setText(PROVIDERS[provider_id].default_base)
        self._sync_provider_note()
        self._resolved_provider = "" if provider_id == "auto" else provider_id
        self._status.setText("等待连接")
        self._route.set_route("idle", self._connection_label())
        self._set_catalog_state("idle")
        self._sync_privacy_scope()
        self._sync_use_state()

    def _current_consent_scope(self) -> str:
        try:
            return remote_data_scope(
                self._resolved_provider or self._current_provider_id(),
                self._api_base.text(),
            )
        except RuntimeError:
            return ""

    def _endpoint_changed(self) -> None:
        current_base = self._api_base.text().strip().rstrip("/")
        if current_base == self._last_api_base:
            self._sync_privacy_scope()
            return
        self._verified_catalog_signature = None
        self._saved_official_signature = None
        previous_base = self._last_api_base
        self._last_api_base = current_base
        had_catalog = bool(self._models or self._model_list.count())
        self._models.clear()
        self._clear_model_list()
        self._search.clear()
        self._sync_model_list_focus()
        if previous_base:
            self._manual_model.clear()
        provider_id = self._current_provider_id()
        self._resolved_provider = "" if provider_id == "auto" else provider_id
        self._sync_provider_note()
        if had_catalog or previous_base:
            self._status.setText("服务地址已更改，请重新读取可用模型")
            self._route.set_route("idle", self._connection_label())
            self._set_catalog_state(
                "idle",
                "服务地址已经变化。请重新读取该服务真正可用的模型，或填写新的模型 ID。",
            )
        self._sync_privacy_scope()

    def _credential_changed(self) -> None:
        self._verified_catalog_signature = None
        self._saved_official_signature = None
        if self._models or self._model_list.count():
            self._models.clear()
            self._clear_model_list()
            self._search.clear()
            self._sync_model_list_focus()
            self._status.setText("API Key 已更改，请重新读取可用模型")
            self._route.set_route("idle", self._connection_label())
            self._set_catalog_state(
                "idle",
                "当前密钥可用的模型可能不同，请重新读取模型目录。手动填写的模型 ID 已保留。",
            )
        elif (
            self._api_key.text().strip()
            and self._requires_verified_official_catalog()
        ):
            self._status.setText("API Key 已填写，请读取官方可用模型")
            self._route.set_route("idle", self._connection_label())
            self._set_catalog_state(
                "idle",
                "先读取官方服务对当前 Key 开放的模型，"
                f"再选择一个模型继续{self._return_target}。",
            )
        self._sync_use_state()

    def _current_connection_signature(self) -> tuple[str, str, str]:
        raw_api_base = self._api_base.text().strip()
        try:
            api_base = validate_api_base(raw_api_base, allow_empty=True)
        except ModelDiscoveryError:
            api_base = raw_api_base.rstrip("/")
        provider = resolve_provider(
            self._resolved_provider or self._current_provider_id(),
            api_base,
        )
        return provider.id, api_base, self._api_key.text().strip()

    def _requires_verified_official_catalog(self) -> bool:
        try:
            api_base = validate_api_base(
                self._api_base.text(),
                allow_empty=True,
            )
        except ModelDiscoveryError:
            return False
        if not api_base:
            return False
        provider = resolve_provider(
            self._resolved_provider or self._current_provider_id(),
            api_base,
        )
        return bool(
            provider.id != "relay"
            and provider.default_base
            and api_base == provider.default_base.rstrip("/")
        )

    def _official_model_is_verified(self, model_id: str) -> bool:
        if not self._requires_verified_official_catalog():
            return True
        signature = self._current_connection_signature()
        if (
            self._saved_official_signature == signature
            and routing_model_name(signature[0], signature[1], model_id)
            == self._initial_model
        ):
            return True
        return bool(
            self._verified_catalog_signature == signature
            and any(option.model_id == model_id for option in self._models)
        )

    def _sync_privacy_scope(self) -> None:
        scope = self._current_consent_scope()
        endpoint = self._api_base.text().strip() or "尚未选择的模型服务"
        self._privacy_note.setText(
            f"读取模型时会把 API Key 发送到 {endpoint}；课程复盘还会发送必要的项目"
            "文件树、代码片段、Agent 对话片段和练习回答。发送项目前会自动遮盖"
            "常见密钥；请只使用你信任的服务。"
        )
        approved = bool(
            scope
            and self._saved_consent_version == CURRENT_REMOTE_DATA_CONSENT_VERSION
            and self._saved_consent_scope == scope
        )
        self._privacy_consent.blockSignals(True)
        self._privacy_consent.setChecked(approved)
        self._privacy_consent.blockSignals(False)
        self._sync_use_state()

    def _on_scan_clicked(self) -> None:
        if self._active_discovery_serial is not None:
            self._cancel_discovery()
            return
        self._discover()

    def _discover(self) -> None:
        provider_id = self._current_provider_id()
        api_base = self._api_base.text().strip()
        api_key = self._api_key.text().strip()
        if not api_base:
            self._status.setText("请先填写 API Base")
            self._route.set_route("error", self._connection_label())
            self._set_catalog_state("error", "先填写模型服务地址，再读取它提供的模型。")
            return
        if not api_key:
            self._status.setText(
                self._credential_recovery_message or "请先填写 API Key"
            )
            self._route.set_route("error", self._connection_label())
            self._set_catalog_state("needs_key")
            return
        if not self._privacy_consent.isChecked():
            self._status.setText("请先确认 API Key 与项目数据的发送范围")
            self._route.set_route("error", self._connection_label())
            self._set_catalog_state(
                "error",
                "读取模型会把 API Key 发给当前服务。确认下方发送范围后再继续。",
            )
            self._privacy_consent.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        self._discovery_serial += 1
        serial = self._discovery_serial
        self._active_discovery_serial = serial
        self._set_connection_inputs_enabled(False)
        self._scan.setEnabled(True)
        self._scan.setText("停止读取")
        self._scan.setAccessibleName("停止读取模型目录")
        self._status.setText("正在识别服务并读取模型…")
        self._route.set_route("scanning", self._connection_label())
        self._clear_model_list()
        self._sync_model_list_focus()
        self._set_catalog_state("loading")
        task = _DiscoveryTask(
            self._catalog_factory,
            provider_id,
            api_base,
            api_key,
            self._current_consent_scope(),
        )
        task.signals.succeeded.connect(
            lambda result, serial=serial: self._handle_discovery_result(serial, result)
        )
        task.signals.failed.connect(
            lambda message, serial=serial: self._handle_discovery_error(serial, message)
        )
        task.signals.succeeded.connect(lambda _result, task=task: self._release_task(task))
        task.signals.failed.connect(lambda _message, task=task: self._release_task(task))
        self._tasks.append(task)
        QThreadPool.globalInstance().start(task)

    def _handle_discovery_result(
        self,
        serial: int,
        result: DiscoveryResult,
    ) -> None:
        if serial != self._active_discovery_serial:
            return
        self._active_discovery_serial = None
        self._apply_discovery_result(result)

    def _handle_discovery_error(self, serial: int, message: str) -> None:
        if serial != self._active_discovery_serial:
            return
        self._active_discovery_serial = None
        self._apply_discovery_error(message)

    def _retire_discovery_tasks(self) -> None:
        for task in tuple(self._tasks):
            task.request_stop()
        self._active_discovery_serial = None
        self._discovery_serial += 1

    def _cancel_discovery(self, *, silent: bool = False) -> None:
        if self._active_discovery_serial is None:
            return
        self._retire_discovery_tasks()
        self._set_connection_inputs_enabled(True)
        self._restore_scan_command()
        if not silent:
            self._status.setText(
                "已停止读取。请重试官方模型目录。"
                if self._requires_verified_official_catalog()
                else "已停止读取。可以修改连接信息或直接填写模型名称。"
            )
            self._route.set_route("idle", self._connection_label())
            self._set_catalog_state(
                "idle",
                (
                    "模型目录读取已停止；官方直连需要成功读取目录后才能继续。"
                    if self._requires_verified_official_catalog()
                    else "模型目录读取已停止；手动填写的模型 ID 不会丢失。"
                ),
            )

    def done(self, result: int) -> None:
        self._retire_discovery_tasks()
        super().done(result)

    def reject(self) -> None:
        self._cancel_discovery(silent=True)
        super().reject()

    def closeEvent(self, event):  # noqa: N802 - Qt override
        self._cancel_discovery(silent=True)
        super().closeEvent(event)

    def _restore_scan_command(self) -> None:
        self._scan.setText("读取可用模型  →")
        self._scan.setAccessibleName("连接并读取可用模型")

    @Slot(object)
    def _apply_discovery_result(self, result: DiscoveryResult) -> None:
        self._resolved_provider = result.provider_id
        self._models = list(result.models)
        self._verified_catalog_signature = self._current_connection_signature()
        self._render_models(self._models)
        self._status.setText(
            f"已读取 {len(result.models)} 个可用模型 · {result.protocol}"
        )
        self._route.set_route("ready", result.provider_name)
        self._set_connection_inputs_enabled(True)
        self._restore_scan_command()
        self._set_catalog_state("ready" if result.models else "empty")
        if self._model_list.count():
            current = self._manual_model.text().strip()
            match = next(
                (
                    index
                    for index in range(self._model_list.count())
                    if self._model_list.item(index).data(Qt.ItemDataRole.UserRole) == current
                ),
                0,
            )
            self._model_list.setCurrentRow(match)
        self._sync_use_state()

    @Slot(str)
    def _apply_discovery_error(self, message: str) -> None:
        self._verified_catalog_signature = None
        self._status.setText(message)
        self._route.set_route("error", self._connection_label())
        self._set_catalog_state("error")
        self._set_connection_inputs_enabled(True)
        self._restore_scan_command()
        self._sync_use_state()

    def _set_connection_inputs_enabled(self, enabled: bool) -> None:
        self._provider.setEnabled(enabled)
        self._api_base.setEnabled(enabled)
        self._api_key.setEnabled(enabled)
        self._scan.setEnabled(enabled)

    def _release_task(self, task: _DiscoveryTask) -> None:
        if task in self._tasks:
            self._tasks.remove(task)

    def _clear_model_list(self) -> None:
        previous = self._model_list.blockSignals(True)
        try:
            self._model_list.clear()
        finally:
            self._model_list.blockSignals(previous)

    def _render_models(self, model_options: list[ModelOption]) -> None:
        self._clear_model_list()
        for model in model_options:
            display_name = (model.display_name or model.model_id).strip()
            metadata: list[str] = []
            if display_name.casefold() != model.model_id.strip().casefold():
                metadata.append(model.model_id)
            if model.context_window:
                metadata.append(f"{model.context_window // 1000}k context")
            item_text = display_name
            if metadata:
                item_text += f"\n{'  ·  '.join(metadata)}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, model.model_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, asdict(model))
            item.setSizeHint(QSize(0, 58 if metadata else 42))
            self._model_list.addItem(item)
        self._sync_model_list_focus()
        self._set_catalog_state("ready" if model_options else "empty")
        self._filter_models(self._search.text())

    def _sync_model_list_focus(self) -> None:
        has_models = self._model_list.count() > 0
        self._search.setVisible(has_models)
        self._model_list.setFocusPolicy(
            Qt.FocusPolicy.StrongFocus if has_models else Qt.FocusPolicy.NoFocus
        )
        self._model_list.setAccessibleDescription(
            f"{self._model_list.count()} 个可用模型; 使用方向键选择"
            if has_models
            else "连接服务后，这里会显示可用模型"
        )

    def _set_catalog_state(self, state: str, detail: str = "") -> None:
        if state == "ready" and self._model_list.count():
            self._catalog_stack.setCurrentWidget(self._model_list)
            self._search.setVisible(True)
            return

        messages = {
            "idle": (
                "连接模型服务",
                "填写 API Key 后读取服务真正可用的模型；也可以在下方直接填写模型 ID。",
            ),
            "needs_key": (
                (
                    "重新输入 API Key"
                    if self._credential_recovery_message
                    else "输入 API Key"
                ),
                "连接后会显示当前服务真正可用的模型。已经保留的模型 ID 不会丢失。",
            ),
            "loading": (
                "正在读取模型目录",
                "debrief 正在识别服务协议并核对当前密钥可用的模型。",
            ),
            "empty": (
                "服务没有返回模型目录",
                f"你仍可在下方填写服务支持的模型 ID，然后保存并返回{self._return_target}。",
            ),
            "error": (
                "模型目录暂未读取",
                "检查连接信息后重试，或在下方直接填写服务支持的模型 ID。",
            ),
        }
        if self._requires_verified_official_catalog():
            messages.update(
                {
                    "idle": (
                        "读取官方模型目录",
                        "填写 API Key 后读取官方服务当前可用的模型；未经验证的模型 ID 不能保存。",
                    ),
                    "empty": (
                        "官方服务没有返回可用模型",
                        "检查 API Key 权限后重试。官方直连不能使用未在目录中返回的模型。",
                    ),
                    "error": (
                        "官方模型目录未通过验证",
                        f"检查连接信息后重试；成功读取目录并选择模型后才能继续{self._return_target}。",
                    ),
                }
            )
        title, default_detail = messages.get(state, messages["idle"])
        self._catalog_empty_title.setText(title)
        self._catalog_empty_detail.setText(detail or default_detail)
        description = f"{title}。{detail or default_detail}"
        self._catalog_empty.setAccessibleName(title)
        self._catalog_empty.setAccessibleDescription(description)
        self._catalog_stack.setCurrentWidget(self._catalog_empty)
        self._search.setVisible(False)

    def _filter_models(self, query: str) -> None:
        needle = (query or "").strip().lower()
        for index in range(self._model_list.count()):
            item = self._model_list.item(index)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _select_list_item(self, current: QListWidgetItem | None, _previous=None) -> None:
        if current is not None:
            self._manual_model.setText(str(current.data(Qt.ItemDataRole.UserRole) or ""))

    def _sync_use_state(self) -> None:
        if not self._api_base.text().strip():
            reason = "填写 API Base 后可用"
        elif not self._api_key.text().strip():
            reason = (
                f"重新输入 API Key 以继续{self._return_target}"
                if self._credential_recovery_message
                else "填写 API Key 后可用"
            )
        elif not self._manual_model.text().strip():
            reason = "选择或填写模型后可用"
        elif not self._privacy_consent.isChecked():
            reason = "确认项目数据发送范围后可用"
        elif (
            self._requires_verified_official_catalog()
            and not self._official_model_is_verified(self._manual_model.text().strip())
        ):
            if self._verified_catalog_signature != self._current_connection_signature():
                reason = "先读取官方可用模型"
            else:
                reason = "请选择官方目录返回的模型"
        else:
            reason = f"保存此模型并返回{self._return_target}"
        enabled = reason == f"保存此模型并返回{self._return_target}"
        self._use.setEnabled(enabled)
        self._use.setAccessibleDescription(reason)
        self._use.setToolTip(reason)

    def _accept_selection(self) -> None:
        model = self._manual_model.text().strip()
        if not model:
            self._status.setText("请选择模型，或手动填写模型名称")
            return
        if not self._api_key.text().strip():
            self._status.setText(
                self._credential_recovery_message or "请先填写 API Key"
            )
            self._route.set_route("error", self._connection_label())
            return
        try:
            validate_api_base(self._api_base.text())
        except ModelDiscoveryError as exc:
            self._status.setText(str(exc))
            self._route.set_route("error", self._connection_label())
            return
        if not self._privacy_consent.isChecked():
            self._status.setText("请先确认项目数据的发送范围")
            self._privacy_consent.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        if not self._official_model_is_verified(model):
            self._status.setText("请先读取官方可用模型，并从目录中选择一个模型")
            self._route.set_route("error", self._connection_label())
            self._set_catalog_state(
                "error",
                "当前模型没有经过官方目录验证。读取目录并选择可用模型后再继续。",
            )
            self._scan.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        self.accept()

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
        return label

    @staticmethod
    def _section_label(title: str, code: str) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        heading = QLabel(title)
        heading.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 680; background: transparent;"
        )
        layout.addWidget(heading)
        protocol = QLabel(code)
        protocol.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-family: {theme.FONT_MONO}; font-size: 9px; background: transparent;"
        )
        layout.addWidget(protocol)
        layout.addStretch(1)
        return widget

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(QRectF(self.rect()), QColor(theme.WORKSPACE_BG))
        rect = QRectF(self.rect()).adjusted(24, 18, -24, -18)
        line = QLinearGradient(rect.topLeft(), rect.topRight())
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.34, QColor(255, 255, 255, 16))
        line.setColorAt(0.78, QColor(174, 231, 255, 12))
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(line), 0.62))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.end()
