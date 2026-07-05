"""loguru 配置。"""
from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger


def setup_logger(log_dir: Path | None = None) -> None:
    logger.remove()
    # windowed/frozen .exe sys.stderr 是 None, 不能加 stderr sink
    if sys.stderr is not None:
        logger.add(
            sys.stderr,
            level="INFO",
            format="<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | <cyan>{name}:{line}</cyan> - {message}",
        )
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        logger.add(
            log_dir / "debrief_{time:YYYY-MM-DD}.log",
            rotation="00:00",
            retention="14 days",
            level="DEBUG",
            encoding="utf-8",
        )
