from __future__ import annotations


def test_line_replay_controller_sends_replay_anchor_language() -> None:
    from debrief.app.chat_controller import ChatController

    class RecordingController(ChatController):
        def __init__(self) -> None:
            self.calls: list[tuple[str, str]] = []

        def send_to_llm(self, user_question: str, *, mode: str = "free") -> None:
            self.calls.append((user_question, mode))

    controller = RecordingController()

    controller.on_replay_line_requested(12)
    controller.on_explain_line_requested(13)

    assert controller.calls == [
        ("复盘第 12 行", "anchor"),
        ("复盘第 13 行", "anchor"),
    ]


def test_missing_api_key_opens_the_model_picker() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg: dict[str, str] = {}
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1
            self._cfg["api_key"] = "configured-by-picker"

    window = MainWindowStub()
    controller = ChatController(window)  # type: ignore[arg-type]

    assert controller.ensure_api_key() is True
    assert window.model_picker_calls == 1


def test_cancelled_model_picker_keeps_replay_blocked() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg: dict[str, str] = {}
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1

    window = MainWindowStub()
    controller = ChatController(window)  # type: ignore[arg-type]

    assert controller.ensure_api_key() is False
    assert window.model_picker_calls == 1


def test_existing_api_key_does_not_reopen_the_model_picker() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg = {"api_key": "already-configured"}
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1

    window = MainWindowStub()
    controller = ChatController(window)  # type: ignore[arg-type]

    assert controller.ensure_api_key() is True
    assert window.model_picker_calls == 0
