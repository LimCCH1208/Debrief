#!/usr/bin/env python3
"""Loopback-only OpenAI-compatible relay for packaged UI acceptance.

This server is deliberately deterministic and must never be used as a model
substitute in production. It exists so the signed/packaged application can
exercise its real HTTP, SSE, worker, queue, and persistence paths without
spending provider credits or transmitting project code.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


MODEL_ID = "debrief-qa-teacher"
DEFAULT_RESPONSE = (
    "这一行先等待 agent 读取项目历史，再把结果交给下一步。"
    "生活里像先拿到快递单，再按单号取包裹；如果读取失败，后面的复盘路线就没有输入。"
    "回到代码看，await 保证 trace 准备好以后才继续调用下一行。"
)
SKELETON_RESPONSE = {
    "lessons": [
        {
            "id": "lesson_01",
            "title": "程序从哪里开始运行",
            "part": 1,
            "prereqs": [],
            "concept_refs": ["entry_point"],
            "user_code_refs": [],
            "estimated_minutes": 5,
        },
        {
            "id": "lesson_02",
            "title": "变量如何保存项目状态",
            "part": 1,
            "prereqs": ["lesson_01"],
            "concept_refs": ["variable"],
            "user_code_refs": [],
            "estimated_minutes": 6,
        },
        {
            "id": "lesson_03",
            "title": "函数如何串起一次任务",
            "part": 2,
            "prereqs": ["lesson_02"],
            "concept_refs": ["function", "call"],
            "user_code_refs": [],
            "estimated_minutes": 7,
        },
        {
            "id": "lesson_04",
            "title": "异步任务为什么需要等待",
            "part": 3,
            "prereqs": ["lesson_03"],
            "concept_refs": ["async", "await"],
            "user_code_refs": [],
            "estimated_minutes": 8,
        },
        {
            "id": "lesson_05",
            "title": "从入口复盘完整执行路线",
            "part": 4,
            "prereqs": ["lesson_04"],
            "concept_refs": ["control_flow"],
            "user_code_refs": [],
            "estimated_minutes": 8,
        },
    ]
}


def _message_text(payload: dict[str, Any]) -> str:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return ""
    return json.dumps(messages, ensure_ascii=False)


def _response_for_payload(payload: dict[str, Any]) -> str:
    prompt = _message_text(payload)
    if (
        "debrief 复盘路线规划器" in prompt
        or ("课程地图" in prompt and "lessons" in prompt)
    ):
        return json.dumps(SKELETON_RESPONSE, ensure_ascii=False)
    return DEFAULT_RESPONSE


def _completion_chunks(content: str) -> list[str]:
    width = max(1, len(content) // 3)
    return [content[index:index + width] for index in range(0, len(content), width)]


def _sse_body(content: str) -> bytes:
    rows: list[str] = []
    for chunk in _completion_chunks(content):
        payload = {
            "id": "chatcmpl-debrief-qa",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": MODEL_ID,
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": chunk},
                    "finish_reason": None,
                }
            ],
        }
        rows.append(f"data: {json.dumps(payload, ensure_ascii=False)}\n\n")
    stop = {
        "id": "chatcmpl-debrief-qa",
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": MODEL_ID,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    rows.append(f"data: {json.dumps(stop, ensure_ascii=False)}\n\n")
    rows.append("data: [DONE]\n\n")
    return "".join(rows).encode("utf-8")


class _RequestLog:
    def __init__(self, path: Path | None):
        self._path = path
        self._lock = threading.Lock()

    def append(self, payload: dict[str, Any]) -> None:
        if self._path is None:
            return
        row = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(row + "\n")


class QAOpenAIHandler(BaseHTTPRequestHandler):
    server_version = "debrief-qa-relay/1"

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        expected = getattr(self.server, "expected_key", "")
        return not expected or self.headers.get("Authorization") == f"Bearer {expected}"

    def do_GET(self) -> None:  # noqa: N802 - stdlib HTTP hook
        if self.path != "/v1/models":
            self._send_json(404, {"error": {"message": "not found"}})
            return
        if not self._authorized():
            self._send_json(401, {"error": {"message": "invalid QA credential"}})
            return
        self.server.request_log.append({"method": "GET", "path": self.path})
        self._send_json(
            200,
            {
                "object": "list",
                "data": [
                    {
                        "id": MODEL_ID,
                        "object": "model",
                        "owned_by": "debrief-local-qa",
                    }
                ],
            },
        )

    def do_POST(self) -> None:  # noqa: N802 - stdlib HTTP hook
        if self.path != "/v1/chat/completions":
            self._send_json(404, {"error": {"message": "not found"}})
            return
        if not self._authorized():
            self._send_json(401, {"error": {"message": "invalid QA credential"}})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            self._send_json(400, {"error": {"message": "invalid JSON"}})
            return

        messages = payload.get("messages") if isinstance(payload, dict) else []
        self.server.request_log.append(
            {
                "method": "POST",
                "path": self.path,
                "model": payload.get("model"),
                "stream": bool(payload.get("stream")),
                "message_count": len(messages) if isinstance(messages, list) else 0,
            }
        )
        response = _response_for_payload(payload)
        if not payload.get("stream"):
            self._send_json(
                200,
                {
                    "id": "chatcmpl-debrief-qa",
                    "object": "chat.completion",
                    "created": int(time.time()),
                    "model": MODEL_ID,
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": response},
                            "finish_reason": "stop",
                        }
                    ],
                },
            )
            return

        body = _sse_body(response)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: Any) -> None:
        return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18791)
    parser.add_argument("--api-key", default="sk-debrief-local-qa")
    parser.add_argument("--request-log", type=Path)
    parser.add_argument("--ready-file", type=Path)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), QAOpenAIHandler)
    server.expected_key = args.api_key
    server.request_log = _RequestLog(args.request_log)
    if args.ready_file is not None:
        args.ready_file.parent.mkdir(parents=True, exist_ok=True)
        args.ready_file.write_text(
            json.dumps({"host": "127.0.0.1", "port": args.port}),
            encoding="utf-8",
        )
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
