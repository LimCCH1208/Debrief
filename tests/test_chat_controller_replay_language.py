from __future__ import annotations

from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)


_TEST_API_BASE = "https://relay.example.com/v1"


def _consented_config(*, api_key: str, model: str) -> dict[str, object]:
    return {
        "api_key": api_key,
        "model": model,
        "provider": "relay",
        "api_base": _TEST_API_BASE,
        "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
        "remote_data_consent_scope": remote_data_scope("relay", _TEST_API_BASE),
    }


def test_line_replay_controller_sends_replay_anchor_language() -> None:
    from debrief.app.chat_controller import ChatController

    class RecordingController(ChatController):
        def __init__(self) -> None:
            self.calls: list[tuple[str, str, bool]] = []

        def send_to_llm(
            self,
            user_question: str,
            *,
            mode: str = "free",
            persist_user_message: bool = True,
        ) -> None:
            self.calls.append((user_question, mode, persist_user_message))

    controller = RecordingController()

    controller.on_replay_line_requested(12)
    controller.on_explain_line_requested(13)
    controller.on_replay_retry_requested(14)

    assert controller.calls == [
        ("复盘第 12 行", "anchor", True),
        ("复盘第 13 行", "anchor", True),
        ("复盘第 14 行", "anchor", False),
    ]


def test_concept_expansion_uses_current_replay_entry_api() -> None:
    from types import SimpleNamespace

    from debrief.app.chat_controller import ChatController

    entries: list[str] = []
    calls: list[tuple[str, str]] = []
    controller = ChatController(SimpleNamespace(
        _current_ctx=SimpleNamespace(file_rel="app.py"),
        _chat_panel=SimpleNamespace(add_user_replay_entry=entries.append),
    ))
    controller.send_to_llm = (
        lambda question, *, mode="free", **_kwargs:
        calls.append((question, mode))
    )

    controller.on_expansion_requested("principle")

    assert entries == ["点了 [原理]"]
    assert calls and calls[0][1] == "free"


def test_replay_retry_reuses_one_user_cue_and_frozen_session(monkeypatch) -> None:
    from types import SimpleNamespace

    from debrief.app.chat_controller import ChatController

    stored = [{"role": "user", "content": "复盘第 1 行"}]
    writes: list[tuple[int, str, str]] = []
    captured: dict[str, object] = {}

    class DBStub:
        def list_messages(self, session_id: int) -> list[dict]:
            assert session_id == 7
            return list(stored)

        def add_message(self, session_id: int, role: str, content: str) -> None:
            writes.append((session_id, role, content))

        def find_agent_history_for_file(self, *_args, **_kwargs) -> list[dict]:
            return []

    class ChatPanelStub:
        def set_stream_mode(self, mode: str) -> None:
            captured["mode"] = mode

        def start_stream(self, builder, *, model: str) -> bool:
            captured["builder"] = builder
            captured["model"] = model
            return True

        def set_current_context(self, *_args) -> None:
            pass

    def fake_build_messages(**kwargs):
        captured["prior"] = kwargs["prior_messages"]
        captured["question"] = kwargs["user_question"]
        return [{"role": "user", "content": kwargs["user_question"]}]

    monkeypatch.setattr(
        "debrief.app.chat_controller.debrief_prompter.build_messages",
        fake_build_messages,
    )
    router = SimpleNamespace(
        config=SimpleNamespace(model="openai/replay-model"),
        ask_with_messages=lambda *_args, **_kwargs: None,
    )
    mw = SimpleNamespace(
        _current_ctx=SimpleNamespace(
            file_rel="app.py",
            line=1,
            line_text="async def build_route(agent, project):",
        ),
        _current_session_id=7,
        _project_id=None,
        _concepts=[],
        _cfg=_consented_config(
            api_key="configured",
            model="openai/replay-model",
        ),
        _db=DBStub(),
        _code_panel=SimpleNamespace(
            current_file_lines=lambda: ["async def build_route(agent, project):"],
        ),
        _chat_panel=ChatPanelStub(),
        _router=router,
    )
    controller = ChatController(mw)  # type: ignore[arg-type]

    controller.on_replay_retry_requested(1)

    assert captured["prior"] == []
    assert captured["question"] == "复盘第 1 行"
    assert writes == []

    mw._current_session_id = 9
    controller.on_assistant_done("async 已解释完成")

    assert writes == [(7, "assistant", "async 已解释完成")]

    stored.clear()
    writes.clear()
    mw._current_session_id = 7
    controller.on_replay_retry_requested(1)

    assert writes == []


def test_busy_chat_stream_reports_visible_recovery_without_persisting(monkeypatch) -> None:
    from types import SimpleNamespace

    from debrief.app.chat_controller import ChatController

    errors: list[str] = []
    writes: list[tuple[int, str, str]] = []

    class _DB:
        def find_agent_history_for_file(self, *_args, **_kwargs) -> list[dict]:
            return []

        def list_messages(self, _session_id: int) -> list[dict]:
            return []

        def add_message(self, session_id: int, role: str, content: str) -> None:
            writes.append((session_id, role, content))

    class _Panel:
        def set_stream_mode(self, _mode: str) -> None:
            pass

        def start_stream(self, _builder, *, model: str) -> bool:
            assert model == "openai/replay-model"
            return False

        def append_error(self, message: str) -> None:
            errors.append(message)

    monkeypatch.setattr(
        "debrief.app.chat_controller.debrief_prompter.build_messages",
        lambda **_kwargs: [{"role": "user", "content": "复盘第 1 行"}],
    )
    router = SimpleNamespace(
        config=SimpleNamespace(model="openai/replay-model"),
        ask_with_messages=lambda *_args, **_kwargs: None,
    )
    mw = SimpleNamespace(
        _current_ctx=SimpleNamespace(
            file_rel="app.py",
            line=1,
            line_text="result = await load()",
        ),
        _current_session_id=7,
        _project_id=None,
        _concepts=[],
        _cfg=_consented_config(
            api_key="configured",
            model="openai/replay-model",
        ),
        _db=_DB(),
        _code_panel=SimpleNamespace(
            current_file_lines=lambda: ["result = await load()"],
        ),
        _chat_panel=_Panel(),
        _router=router,
    )

    ChatController(mw).on_replay_line_requested(1)

    assert writes == []
    assert errors == [
        "上一条复盘仍在结束连接。完成后即可继续，当前输入和代码位置不会丢失。"
    ]


def test_line_change_starts_a_new_replay_session() -> None:
    from types import SimpleNamespace

    from debrief.app.chat_controller import ChatController
    from debrief.util.line_context import LineContext

    contexts: list[tuple[str, int, str]] = []
    mw = SimpleNamespace(
        _current_ctx=LineContext(file_rel="app.py", line=1, line_text="first"),
        _current_session_id=7,
        _chat_panel=SimpleNamespace(
            set_current_context=lambda file_rel, line, text: contexts.append(
                (file_rel, line, text)
            ),
        ),
    )

    ChatController(mw).on_line_focused("app.py", 2, "second")

    assert mw._current_session_id is None
    assert mw._current_ctx == LineContext(file_rel="app.py", line=2, line_text="second")
    assert contexts == [("app.py", 2, "second")]


def test_concept_click_opens_its_exact_line_as_replay_context(tmp_path) -> None:
    from types import SimpleNamespace

    from debrief.app.chat_controller import ChatController

    project = tmp_path / "project"
    project.mkdir()
    source = project / "worker.py"
    source.write_text("first = 1\nsecond = 2\n", encoding="utf-8")
    opened: list[tuple[object, int]] = []
    tools: list[str] = []
    mw = SimpleNamespace(
        _concepts=[{
            "id": 9,
            "name": "异步任务",
            "file_path": "worker.py",
            "line": 2,
        }],
        _project_root=project,
        _toggle_evidence_tool=tools.append,
        _code_panel=SimpleNamespace(
            open_file=lambda path, *, line=1: opened.append((path, line)) or line,
        ),
    )

    opened_concept = ChatController(mw).on_concept_clicked(9, "异步任务")

    assert opened_concept is True
    assert tools == ["review"]
    assert opened == [(source, 2)]


def test_concept_actions_reject_evidence_outside_project_without_stale_submit(
    tmp_path,
) -> None:
    from types import SimpleNamespace

    from debrief.app.chat_controller import ChatController
    from debrief.util.line_context import LineContext

    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("secret = True\n", encoding="utf-8")
    opened: list[tuple[object, int]] = []
    tools: list[str] = []
    submitted: list[str] = []
    errors: list[str] = []
    mw = SimpleNamespace(
        _concepts=[{
            "id": 10,
            "name": "越界概念",
            "file_path": str(outside),
            "line": 1,
        }],
        _project_root=project,
        _current_ctx=LineContext(
            file_rel="previous.py",
            line=7,
            line_text="previous = True",
        ),
        _toggle_evidence_tool=tools.append,
        _code_panel=SimpleNamespace(
            open_file=lambda path, *, line=1: opened.append((path, line)) or line,
        ),
        _chat_panel=SimpleNamespace(
            append_error=errors.append,
            _on_user_submit=submitted.append,
        ),
    )
    controller = ChatController(mw)

    assert controller.on_concept_clicked(10, "越界概念") is False
    controller.on_concept_ask_ai(10, "越界概念")

    assert tools == []
    assert opened == []
    assert submitted == []
    assert errors == ["越界概念 暂无可定位的项目代码证据。"]


def test_missing_api_key_opens_the_model_picker() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg: dict[str, str] = {}
            self._router = None
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1
            self._cfg.update(_consented_config(
                api_key="configured-by-picker",
                model="openai/selected",
            ))

    window = MainWindowStub()
    controller = ChatController(window)  # type: ignore[arg-type]

    assert controller.ensure_api_key() is True
    assert window.model_picker_calls == 1


def test_cancelled_model_picker_keeps_replay_blocked() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg: dict[str, str] = {}
            self._router = None
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1

    window = MainWindowStub()
    controller = ChatController(window)  # type: ignore[arg-type]

    assert controller.ensure_api_key() is False
    assert window.model_picker_calls == 1


def test_code_replay_retries_credential_recovery_before_opening_picker() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg: dict[str, str] = {}
            self._router = None
            self.recovery_calls: list[tuple[bool, str]] = []
            self.model_picker_calls = 0

        def _recover_or_open_model_picker(
            self,
            *,
            resume_course: bool,
            return_context: str,
        ) -> None:
            self.recovery_calls.append((resume_course, return_context))
            self._cfg.update(_consented_config(
                api_key="restored-from-keychain",
                model="openai/selected",
            ))

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1

    window = MainWindowStub()

    assert ChatController(window).ensure_api_key() is True  # type: ignore[arg-type]
    assert window.recovery_calls == [(False, "code_replay")]
    assert window.model_picker_calls == 0


def test_existing_api_key_does_not_reopen_the_model_picker() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg = _consented_config(
                api_key="already-configured",
                model="openai/selected",
            )
            self._router = None
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1

    window = MainWindowStub()
    controller = ChatController(window)  # type: ignore[arg-type]

    assert controller.ensure_api_key() is True
    assert window.model_picker_calls == 0


def test_api_key_without_model_reopens_the_model_picker() -> None:
    from debrief.app.chat_controller import ChatController

    class MainWindowStub:
        def __init__(self) -> None:
            self._cfg = _consented_config(
                api_key="already-configured",
                model="",
            )
            self._router = None
            self.model_picker_calls = 0

        def _open_model_picker(self) -> None:
            self.model_picker_calls += 1

    window = MainWindowStub()

    assert ChatController(window).ensure_api_key() is False
    assert window.model_picker_calls == 1


def test_late_chat_result_cannot_update_concepts_after_project_switch() -> None:
    from debrief.app.chat_controller import ChatController

    class _DB:
        def __init__(self) -> None:
            self.messages = []
            self.status_updates = []

        def add_message(self, session_id: int, role: str, content: str) -> None:
            self.messages.append((session_id, role, content))

        def update_concepts_status_by_names(self, *args) -> None:
            self.status_updates.append(args)

    class _ConceptPanel:
        def update_status_by_name(self, *_args) -> None:
            raise AssertionError("stale chat must not update the new project UI")

    db = _DB()
    mw = type(
        "Window",
        (),
        {
            "_db": db,
            "_project_epoch": 8,
            "_project_id": 2,
            "_concepts": [{"name": "CurrentProjectConcept"}],
            "_concept_panel": _ConceptPanel(),
        },
    )()
    controller = ChatController(mw)
    controller._active_session_id = 11
    controller._active_project_epoch = 7
    controller._active_project_id = 1

    controller.on_assistant_done("CurrentProjectConcept")

    assert db.messages == [(11, "assistant", "CurrentProjectConcept")]
    assert db.status_updates == []


def test_late_chat_result_from_previous_model_is_not_persisted() -> None:
    from debrief.app.chat_controller import ChatController

    class _DB:
        def __init__(self) -> None:
            self.messages = []

        def add_message(self, *args) -> None:
            self.messages.append(args)

    db = _DB()
    mw = type(
        "Window",
        (),
        {
            "_db": db,
            "_model_epoch": 5,
            "_project_epoch": 2,
            "_project_id": 9,
            "_concepts": [{"name": "OldModelConcept"}],
        },
    )()
    controller = ChatController(mw)
    controller._active_session_id = 17
    controller._active_project_epoch = 2
    controller._active_project_id = 9
    controller._active_model_epoch = 4

    controller.on_assistant_done("OldModelConcept")

    assert db.messages == []


def test_inline_review_discards_callbacks_after_model_or_project_switch(monkeypatch) -> None:
    from types import SimpleNamespace

    from PySide6 import QtCore

    from debrief.app.chat_controller import ChatController

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

        def emit(self, *args) -> None:
            for callback in list(self.callbacks):
                callback(*args)

    class _Worker:
        def __init__(self, *_args, **_kwargs) -> None:
            self.chunk = _Signal()
            self.finished = _Signal()
            self.failed = _Signal()
            self.stop_requested = False

        def moveToThread(self, _thread) -> None:  # noqa: N802
            pass

        def run(self) -> None:
            pass

        def request_stop(self) -> None:
            self.stop_requested = True

        def deleteLater(self) -> None:  # noqa: N802
            pass

    class _Thread:
        def __init__(self) -> None:
            self.started = _Signal()
            self.finished = _Signal()
            self.quit_called = False
            self.interrupted = False

        def start(self) -> None:
            pass

        def quit(self) -> None:
            self.quit_called = True
            self.finished.emit()

        def requestInterruption(self) -> None:  # noqa: N802
            self.interrupted = True

        def deleteLater(self) -> None:  # noqa: N802
            pass

    monkeypatch.setattr("debrief.ui.chat_panel.StreamWorker", _Worker)
    monkeypatch.setattr(QtCore, "QThread", _Thread)
    prompt_calls: list[dict] = []

    def build_inline_messages(**kwargs):
        prompt_calls.append(kwargs)
        return []

    monkeypatch.setattr(
        "debrief.app.chat_controller.debrief_prompter.build_inline_review_messages",
        build_inline_messages,
    )
    router = SimpleNamespace(
        config=SimpleNamespace(model="openai/old-model"),
        ask_with_messages=lambda *_args, **_kwargs: None,
    )
    mw = SimpleNamespace(
        _model_epoch=3,
        _project_epoch=7,
        _project_id=1,
        _concepts=[],
        _router=router,
        _cfg=_consented_config(api_key="configured", model="openai/old-model"),
    )
    received: list[tuple[str, str]] = []
    controller = ChatController(mw)  # type: ignore[arg-type]

    worker = controller.send_inline_review(
        lesson_title="异步入口",
        lesson_content_md="正文",
        paragraph_text="段落",
        question="为什么？",
        language_name="TypeScript",
        on_chunk=lambda text: received.append(("chunk", text)),
        on_done=lambda text: received.append(("done", text)),
        on_err=lambda text: received.append(("error", text)),
    )
    mw._model_epoch = 4
    worker.chunk.emit("旧模型片段")
    worker.finished.emit("旧模型答案")

    assert received == []
    assert controller._inline_threads == []
    assert prompt_calls[0]["language_name"] == "TypeScript"

    project_worker = controller.send_inline_review(
        lesson_title="异步入口",
        lesson_content_md="正文",
        paragraph_text="段落",
        question="为什么？",
        on_chunk=lambda text: received.append(("chunk", text)),
        on_done=lambda text: received.append(("done", text)),
        on_err=lambda text: received.append(("error", text)),
    )
    mw._project_epoch = 8
    mw._project_id = 2
    project_worker.chunk.emit("旧项目片段")
    project_worker.finished.emit("旧项目答案")

    assert received == []
    assert controller._inline_threads == []
