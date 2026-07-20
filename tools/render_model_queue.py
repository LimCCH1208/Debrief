"""Render provider-neutral live model queue states for visual QA."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "1")
os.environ.setdefault(
    "DEBRIEF_DATA_DIR",
    str(Path("/private/tmp/debrief-render-audit") / Path(__file__).stem),
)
os.environ.setdefault("DEBRIEF_USE_KEYCHAIN", "0")

from PySide6.QtWidgets import QApplication

from debrief.ui.curriculum_view import _LiveModelQueueRail


SCENES = {
    "claude-official": {
        "title": "Claude 正在编排课程路线",
        "message": "已接收项目证据，正在拼接关卡与练习。",
        "model": "anthropic/claude-opus-4-6",
        "chars": 1420,
        "queue": [
            {"code": "01", "label": "扫描证据", "state": "done"},
            {"code": "02", "label": "连接模型", "state": "done"},
            {"code": "03", "label": "接收路线", "state": "active"},
            {"code": "04", "label": "解析缓存", "state": "pending"},
        ],
    },
    "relay-custom": {
        "title": "中转模型正在生成练习",
        "message": "模型响应已建立，练习内容正在实时写入。",
        "model": "openai/custom-recap",
        "chars": 864,
        "queue": [
            {"code": "01", "label": "项目证据", "state": "done"},
            {"code": "02", "label": "模型响应", "state": "done"},
            {"code": "03", "label": "生成练习", "state": "active"},
            {"code": "04", "label": "教学校验", "state": "pending"},
        ],
    },
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    for name, event in SCENES.items():
        queue = _LiveModelQueueRail()
        queue.resize(420, 118)
        queue.apply_generation_progress(event)
        queue.set_animation_phase(0.42)
        queue.show()
        app.processEvents()
        queue.grab().save(str(args.output_dir / f"{name}.png"))
        queue.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
