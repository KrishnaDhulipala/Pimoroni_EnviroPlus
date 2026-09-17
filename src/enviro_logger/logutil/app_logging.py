from __future__ import annotations

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from enviro_logger.config import AppConfig


class LoggingSetup:
    """Configure daily rolling app and error log files."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config

    def configure(self) -> None:
        app_dir = self._config.resolve_path(self._config.paths.app_log_dir)
        error_dir = self._config.resolve_path(self._config.paths.error_log_dir)
        app_dir.mkdir(parents=True, exist_ok=True)
        error_dir.mkdir(parents=True, exist_ok=True)

        formatter = logging.Formatter(
            fmt="%(asctime)s.%(msecs)03d %(levelname)-8s %(name)s %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        root = logging.getLogger()
        root.handlers.clear()
        root.setLevel(logging.INFO)

        app_handler = self._daily_handler(
            app_dir / f"{self._config.logging.app_basename}.log"
        )
        app_handler.setLevel(logging.INFO)
        app_handler.setFormatter(formatter)
        # Keep INFO/WARNING in the app log; ERROR+ goes to the error log.
        app_handler.addFilter(lambda record: record.levelno < logging.ERROR)

        error_handler = self._daily_handler(
            error_dir / f"{self._config.logging.error_basename}.log"
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(formatter)

        console = logging.StreamHandler()
        console.setLevel(logging.INFO)
        console.setFormatter(formatter)

        root.addHandler(app_handler)
        root.addHandler(error_handler)
        root.addHandler(console)

        logging.getLogger("enviro.app").info(
            "Logging configured (daily rotate, retention=%s days)",
            self._config.retention.days,
        )

    @staticmethod
    def _daily_handler(path: Path) -> TimedRotatingFileHandler:
        handler = TimedRotatingFileHandler(
            filename=str(path),
            when="midnight",
            interval=1,
            backupCount=60,
            encoding="utf-8",
            utc=True,
        )
        handler.suffix = "%Y-%m-%d"
        return handler
