from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from enviro_logger.logutil.csv_logger import CsvDataLogger
from enviro_logger.models import METRIC_FIELDS, SensorReading


class DataStore:
    """Thread-safe latest reading plus CSV-backed history for the monitor UI."""

    def __init__(self, csv_logger: CsvDataLogger) -> None:
        self._csv_logger = csv_logger
        self._lock = threading.Lock()
        self._latest: Optional[SensorReading] = None
        self._sample_version = 0

    def set_latest(self, reading: SensorReading) -> None:
        with self._lock:
            self._latest = reading
            self._sample_version += 1

    def get_latest(self) -> Optional[SensorReading]:
        with self._lock:
            return self._latest

    def get_version(self) -> int:
        with self._lock:
            return self._sample_version

    def history(self, window: str) -> dict:
        if window not in {"60m", "24h"}:
            raise ValueError("window must be '60m' or '24h'")
        now = datetime.now(timezone.utc)
        delta = timedelta(minutes=60) if window == "60m" else timedelta(hours=24)
        since = (now - delta).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = self._csv_logger.read_rows(since_utc=since)
        series = {metric: [] for metric in METRIC_FIELDS}
        timestamps: List[str] = []
        for row in rows:
            timestamps.append(row["timestamp"])
            for metric in METRIC_FIELDS:
                series[metric].append(float(row[metric]))
        latest = self.get_latest()
        return {
            "window": window,
            "timestamps": timestamps,
            "series": series,
            "latest": latest.to_api_dict() if latest else None,
            "version": self.get_version(),
        }
