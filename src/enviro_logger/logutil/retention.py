from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread
from typing import List

from enviro_logger.config import AppConfig


class RetentionManager:
    """Delete CSV and log files older than the configured retention period."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._logger = logging.getLogger("enviro.app")
        self._stop = Event()
        self._thread: Thread | None = None

    def purge_once(self) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self._config.retention.days)
        deleted = 0
        for path in self._candidate_files():
            if self._is_older_than(path, cutoff):
                path.unlink(missing_ok=True)
                deleted += 1
                self._logger.info("Retention deleted %s", path)
        if deleted:
            self._logger.info("Retention removed %s file(s)", deleted)
        else:
            self._logger.info("Retention check complete; nothing to delete")
        return deleted

    def start_daily_schedule(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(target=self._run_daily, name="retention", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run_daily(self) -> None:
        while not self._stop.is_set():
            # Sleep in short intervals so shutdown stays responsive.
            # Run shortly after next UTC midnight, then every 24h.
            now = datetime.now(timezone.utc)
            next_midnight = (now + timedelta(days=1)).replace(
                hour=0, minute=5, second=0, microsecond=0
            )
            wait_seconds = max(1.0, (next_midnight - now).total_seconds())
            if self._stop.wait(wait_seconds):
                break
            try:
                self.purge_once()
            except Exception:
                logging.getLogger("enviro.error").exception("Retention purge failed")

    def _candidate_files(self) -> List[Path]:
        roots = [
            self._config.resolve_path(self._config.paths.csv_dir),
            self._config.resolve_path(self._config.paths.app_log_dir),
            self._config.resolve_path(self._config.paths.error_log_dir),
        ]
        files: List[Path] = []
        for root in roots:
            if not root.exists():
                continue
            files.extend(path for path in root.rglob("*") if path.is_file())
        return files

    @staticmethod
    def _is_older_than(path: Path, cutoff: datetime) -> bool:
        mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        return mtime < cutoff
