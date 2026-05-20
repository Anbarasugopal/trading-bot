"""
Structured logging configuration for the Binance Futures Trading Bot.
Outputs rich, structured logs to both console and rotating log files.
"""

import logging
import logging.handlers
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)


class JSONFormatter(logging.Formatter):
    """Emit each log record as a single-line JSON object for machine parsing."""

    RESERVED = {"message", "asctime", "levelname", "name", "pathname", "lineno"}

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        payload: dict = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "line": record.lineno,
        }
        # Attach any extra fields passed via `extra=` kwarg
        for key, value in record.__dict__.items():
            if key not in logging.LogRecord.__dict__ and key not in self.RESERVED and not key.startswith("_"):
                try:
                    json.dumps(value)  # guard – only serialisable extras
                    payload[key] = value
                except (TypeError, ValueError):
                    payload[key] = str(value)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False)


class ColorConsoleFormatter(logging.Formatter):
    """Human-readable, coloured console output."""

    COLORS = {
        "DEBUG": "\033[36m",      # cyan
        "INFO": "\033[32m",       # green
        "WARNING": "\033[33m",    # yellow
        "ERROR": "\033[31m",      # red
        "CRITICAL": "\033[1;31m", # bold red
    }
    RESET = "\033[0m"
    GREY = "\033[90m"

    FMT = "{color}[{level:<8}]{reset} {grey}{ts}{reset}  {msg}"

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        color = self.COLORS.get(record.levelname, "")
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        line = self.FMT.format(
            color=color,
            level=record.levelname,
            reset=self.RESET,
            grey=self.GREY,
            ts=ts,
            msg=record.getMessage(),
        )
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


def setup_logging(
    *,
    console_level: int = logging.INFO,
    file_level: int = logging.DEBUG,
    log_prefix: str = "trading_bot",
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
) -> logging.Logger:
    """
    Configure and return the root application logger.

    Two handlers are attached:
      • Console  – coloured, human-readable, configurable level
      • File     – JSON lines, rotating, always DEBUG level
    """
    root = logging.getLogger("trading_bot")
    root.setLevel(logging.DEBUG)

    if root.handlers:
        return root  # already configured (e.g. in tests)

    # ── Console handler ──────────────────────────────────────────────────────
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(console_level)
    ch.setFormatter(ColorConsoleFormatter())
    root.addHandler(ch)

    # ── Rotating JSON file handler ───────────────────────────────────────────
    log_path = LOG_DIR / f"{log_prefix}.log"
    fh = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    fh.setLevel(file_level)
    fh.setFormatter(JSONFormatter())
    root.addHandler(fh)

    root.info(
        "Logging initialised",
        extra={"log_file": str(log_path), "console_level": logging.getLevelName(console_level)},
    )
    return root
