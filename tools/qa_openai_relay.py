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
LESSON_RESPONSE = {
    "content_md": """## 0. 接上一课
这是第一课，我们从最基础的地方开始：先弄清楚一个程序究竟从哪里开始、电脑接下来会做什么。后面的变量、函数和异步任务都要建立在这个顺序感上，所以这一关先把整条学习路线的地基搭稳。

## 1. 你将学会
学完这节，你能面对一个陌生项目，先找到程序入口，再用自己的话说明电脑会怎样按顺序执行指令。比如看到一个启动文件时，你能判断哪一步先发生、哪一步后发生，而不是把整份代码当成同时运行的一团文字。

## 2. 它是什么 (用类比复盘)
把程序想成剧院正式开场前的一份舞台执行单。观众入场后，舞台监督先确认开场信号，接着灯光、音乐和演员按照执行单上的顺序依次行动，最后观众才看到一场完整演出。如果没有明确的开场信号，所有人都知道自己的工作，却不知道什么时候开始；如果跳过顺序，灯还没亮演员就登场，结果也会混乱。

- 舞台监督收到的开场信号 → 程序找到入口
- 执行单上一项接一项的动作 → 代码按顺序执行指令
- 舞台上最终出现的画面 → 程序运行后产生的结果

这组映射还有一个关键关系：入口 → 第一条动作 → 下一条动作 → 最终结果。类比只帮助建立直觉，真正执行规则是：程序从约定的入口开始，在没有分支或循环改变路线时，按照代码写下的先后顺序向下执行。

## 3. 用法逐步拆
先把“程序”理解成人写给电脑的一组明确指令。电脑不会猜作者心里想什么，也不会自动把最后一行提前完成；它只会从入口接过控制权，再依次处理当前路线上的步骤。阅读陌生项目时，可以把自己当成电脑，用手指沿着执行路线移动，每次只回答三个问题：我从哪里开始、我现在执行哪一步、下一步去哪里。

例子 1：一个只有“启动应用”这一条指令的小程序。电脑先找到入口，再执行唯一的启动动作，所以执行后，应用进入已启动状态。你可以这样判断：先圈出入口，再看入口后紧跟的第一条指令，因为没有别的路线，所以这条指令就是当前结果。

例子 2：执行单依次写着“读取设置”和“显示首页”。电脑先从入口进入，再读取设置，然后才显示首页，所以执行后，首页使用的是已经读到的设置。你可以这样判断：先给两步标上 1 和 2，再检查第二步是否依赖第一步，因为显示首页需要设置，所以不能把顺序倒过来。

例子 3：执行单写着“检查项目”“建立课程地图”“打开第一关”。电脑先检查项目，再根据检查结果建立地图，然后才打开地图上的第一关，所以执行后，用户看到的是与当前项目对应的课程入口。你可以这样判断：先找每一步产生的结果，再看下一步使用了哪个结果，因为后一项需要前一项的产物，所以沿依赖关系就能还原执行路线。

三个例子分别只有一步、两步和三步，但判断方法没有变化：入口确定起点，顺序确定过程，最后一项给出当前可见结果。遇到真实代码时，不需要一次看懂所有细节；先把关键行改写成动作短句，再按编号串起来。只要能稳定回答“现在轮到谁”，后面学习变量保存了什么、函数封装了什么，就有了可以落脚的位置。

## 5. 容易踩的坑
第一，不要把文件最上面出现的每一行都当成业务入口，有些行只是在准备工具。第二，不要认为所有代码同时执行，普通路线仍然有先后。第三，不要只背入口文件名；真正要掌握的是“从起点沿执行关系追踪结果”的方法，这样换一个项目仍然会判断。

## 6. 关键点总结
- 入口决定从哪里开始
- 指令通常按顺序执行
- 后一步可以依赖前一步
- 沿结果追踪执行路线
- 先看主干，再补细节
""",
    "user_code_refs": [],
    "exercises": [
        {
            "type": "describe_state",
            "intro": "请用这一课的三个关键词补全判断：程序会从哪里开始，又会怎样处理后面的指令？",
            "code": "",
            "expected_output": "程序会从入口开始，按顺序执行指令",
            "hint": "回看关键点总结里的前两条，不需要写代码。",
            "explanation": "先找到入口，才能确定第一步；再沿代码顺序向下追踪，所以完整判断是程序从入口开始并按顺序执行指令。容易出错的地方是只说“程序会运行”，却没有交代起点和顺序。",
        },
        {
            "type": "mcq",
            "intro": "一个项目依次执行“读取设置”和“显示首页”。下面哪个判断最准确？",
            "code": "",
            "options": [
                "A. 两步一定同时发生",
                "B. 先读取设置，再用设置显示首页",
                "C. 先显示首页，再决定是否读取设置",
                "D. 顺序不影响最终结果",
            ],
            "expected_output": "B",
            "hint": "看第二步是否需要第一步产生的结果。",
            "explanation": "先执行读取设置，设置结果才会准备好；再显示首页，首页才能使用这些设置，所以 B 正确。其他选项忽略了依赖顺序，这是初学者最容易漏掉的线索。",
        },
    ],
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
    if "debrief 复盘伙伴" in prompt or (
        "content_md" in prompt and "exercises" in prompt
    ):
        return json.dumps(LESSON_RESPONSE, ensure_ascii=False)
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
