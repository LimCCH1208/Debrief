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
