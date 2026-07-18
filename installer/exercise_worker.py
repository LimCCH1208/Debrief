"""Minimal frozen entry for executing exercises inside the OS sandbox."""
from __future__ import annotations

import sys

from debrief.engine.exercise_sandbox import run_sandbox_probe_worker, run_worker_file


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--run":
        return run_worker_file(sys.argv[2])
    if len(sys.argv) == 4 and sys.argv[1] == "--probe":
        return run_sandbox_probe_worker(sys.argv[2], int(sys.argv[3]))
    print("debrief exercise worker is an internal helper", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
