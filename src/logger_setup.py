"""Logging setup for console and file execution logs."""

from datetime import datetime, timezone
import logging
from pathlib import Path


def setup_logging(
    logs_dir: Path,
    run_id: str | None = None,
    level: int = logging.INFO,
) -> tuple[logging.Logger, Path]:
    """Configure structured logging to stdout and a timestamped log file."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    if run_id is None:
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    log_file = logs_dir / f"rpa_challenge_{run_id}.log"
    logger = logging.getLogger("rpa_challenge")
    logger.setLevel(level)
    logger.propagate = False

    # Clear existing handlers if setup_logging is called multiple times (e.g. tests).
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

    return logger, log_file
