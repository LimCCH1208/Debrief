"""Render the visible teacher motion states used by the course page."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("DEBRIEF_REDUCE_MOTION", None)
os.environ.pop("QT_ACCESSIBILITY_REDUCE_MOTION", None)

from PIL import Image
from PySide6.QtCore import QEasingCurve
from PySide6.QtWidgets import QApplication

from debrief.ui.curriculum_view import _TeacherPresenceCue


def _render_teacher(app: QApplication, teacher_id: str, output_dir: Path) -> None:
    cue = _TeacherPresenceCue(teacher_id)
    cue.resize(1200, 112)
    cue.show()
    cue.play_event("answer_correct" if teacher_id == "mira" else "answer_wrong")
    cue._animation.stop()
    easing = QEasingCurve(QEasingCurve.Type.InOutCubic)

    frames: list[Image.Image] = []
    with TemporaryDirectory(prefix=f"debrief-{teacher_id}-motion-") as temp_dir:
        temp_root = Path(temp_dir)
        for index in range(30):
            linear = index / 29.0
            cue._progress = easing.valueForProgress(linear)
            cue.set_animation_phase(index / 45.0)
            cue.update()
            app.processEvents()
            frame_path = temp_root / f"{index:02d}.png"
            cue.grab().save(str(frame_path))
            frames.append(Image.open(frame_path).convert("RGB"))

        for index in range(16):
            cue._progress = 1.0
            cue.set_animation_phase(index / 15.0)
            cue.update()
            app.processEvents()
            frame_path = temp_root / f"idle-{index:02d}.png"
            cue.grab().save(str(frame_path))
            frames.append(Image.open(frame_path).convert("RGB"))

    output = output_dir / f"teacher-{teacher_id}-motion.gif"
    frames[0].save(
        output,
        save_all=True,
        append_images=frames[1:],
        duration=85,
        loop=0,
        optimize=True,
    )
    frames[15].save(output_dir / f"teacher-{teacher_id}-motion-mid.png")
    cue.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    for teacher_id in ("mira", "rowan"):
        _render_teacher(app, teacher_id, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
