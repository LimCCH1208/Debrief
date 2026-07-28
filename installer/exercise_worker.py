"""Minimal frozen entry for executing exercises inside the OS sandbox."""
from __future__ import annotations

import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from debrief.engine.exercise_sandbox import (
    run_node_worker_file,
    run_node_worker_to_files,
    run_sandbox_probe_worker,
    run_worker_file,
)


def _write_result(stdout_path: str, stderr_path: str, callback) -> int:
    stdout = Path(stdout_path)
    stderr = Path(stderr_path)
    with stdout.open("w", encoding="utf-8") as stdout_file, stderr.open(
        "w", encoding="utf-8"
    ) as stderr_file:
        with redirect_stdout(stdout_file), redirect_stderr(stderr_file):
            return int(callback())


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--run":
        return run_worker_file(sys.argv[2])
    if len(sys.argv) == 4 and sys.argv[1] == "--probe":
        return run_sandbox_probe_worker(sys.argv[2], int(sys.argv[3]))
    if len(sys.argv) == 5 and sys.argv[1] == "--node-run":
        return run_node_worker_file(sys.argv[2], sys.argv[3], sys.argv[4])
    if len(sys.argv) == 5 and sys.argv[1] == "--node-probe-run":
        return run_node_worker_file(
            sys.argv[2],
            sys.argv[3],
            sys.argv[4],
            trusted_probe=True,
        )
    if len(sys.argv) == 7 and sys.argv[1] == "--node-run-to-files":
        return run_node_worker_to_files(
            sys.argv[2],
            sys.argv[3],
            sys.argv[4],
            sys.argv[5],
            sys.argv[6],
        )
    if len(sys.argv) == 7 and sys.argv[1] == "--node-probe-to-files":
        return run_node_worker_to_files(
            sys.argv[2],
            sys.argv[3],
            sys.argv[4],
            sys.argv[5],
            sys.argv[6],
            trusted_probe=True,
        )
    if len(sys.argv) == 5 and sys.argv[1] == "--run-to-files":
        return _write_result(
            sys.argv[3],
            sys.argv[4],
            lambda: run_worker_file(sys.argv[2]),
        )
    if len(sys.argv) == 6 and sys.argv[1] == "--probe-to-files":
        return _write_result(
            sys.argv[4],
            sys.argv[5],
            lambda: run_sandbox_probe_worker(sys.argv[2], int(sys.argv[3])),
        )
    print("debrief exercise worker is an internal helper", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
