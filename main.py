"""debrief 入口。等价于 screen-copilot 的 installer/launcher.py。"""
from __future__ import annotations

import sys
from pathlib import Path

# 保证从源码目录直接 `python main.py` 也能 import debrief 包
_SRC = Path(__file__).parent / "src"
if _SRC.exists() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from debrief.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
