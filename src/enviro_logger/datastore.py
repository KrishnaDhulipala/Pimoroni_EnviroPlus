from __future__ import annotations

import math
import threading
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from enviro_logger.config import AppConfig
from enviro_logger.ingest.models import (
    INDOOR_METRIC_COLORS,
    INDOOR_METRIC_LABELS,
    INDOOR_METRIC_TIPS,
    INDOOR_READING_KEYS,
)
from enviro_logger.ingest.remote_csv import EnviroRemoteCsvLogger
from enviro_logger.logutil.csv_logger import CsvDataLogger
from enviro_logger.models import METRIC_FIELDS, METRIC_LABELS, METRIC_TIPS, SensorReading


class DataStore:
    """Thread-safe latest readings + CSV-backed history for local and indoor devices."""

    LOCAL_DEVICE_ID = "local"

    def __init__(
        self,
        config: AppConfig,
        csv_logger: CsvDataLogger,
        remote_logger: Optional[EnviroRemoteCsvLogger] = None,
    ) -> None:
        self._config = config
        self._csv_logger = csv_logger
        self._remote_logger = remote_logger
        self._lock = threading.Lock()
        self._latest: Optional[SensorReading] = None
        self._sample_version = 0

    def set_latest(self, reading: SensorReading) -> None:
        with self._lock:
            self._latest = reading
            self._sample_version += 1

    def bump_version(self) -> None:
        with self._lock:
            self._sample_version += 1

    def get_latest(self) -> Optional[SensorReading]:
        with self._lock:
            return self._latest

    def get_version(self) -> int:
        with self._lock:
            return self._sample_version

    def list_devices(self) -> List[dict]:
        devices = [
            {
                "id": self.LOCAL_DEVICE_ID,
                "kind": "local",
                "label": f"{self._config.device_id} (Enviro+)",
                "device_id": self._config.device_id,
                "location": self._config.location,
            }
        ]
        if self._remote_logger is not None:
            devices.extend(self._remote_logger.list_devices())
        return devices

    def metrics_for_device(self, device_id: str) -> List[dict]:
        if device_id == self.LOCAL_DEVICE_ID:
            return [
                {
                    "key": key,
                    "label": METRIC_LABELS[key][0],
                    "unit": METRIC_LABELS[key][1],
                    "tip": METRIC_TIPS.get(key, METRIC_LABELS[key][0]),
                    "color": None,
                }
                for key in METRIC_FIELDS
            ]
        return [
            {
                "key": key,
                "label": INDOOR_METRIC_LABELS[key][0],
                "unit": INDOOR_METRIC_LABELS[key][1],
                "tip": INDOOR_METRIC_TIPS.get(key, INDOOR_METRIC_LABELS[key][0]),
                "color": INDOOR_METRIC_COLORS.get(key),
            }
            for key in INDOOR_READING_KEYS
        ]

    def latest_for_device(self, device_id: str) -> Optional[dict]:
        if device_id == self.LOCAL_DEVICE_ID:
            latest = self.get_latest()
            return latest.to_api_dict() if latest else None
        uid = self._indoor_uid(device_id)
        if self._remote_logger is None:
            return None
        return self._remote_logger.latest_for_uid(uid)

    def history(self, window: str, device_id: str = LOCAL_DEVICE_ID) -> dict:
        if window not in {"60m", "24h"}:
            raise ValueError("window must be '60m' or '24h'")
        now = datetime.now(timezone.utc)
        delta = timedelta(minutes=60) if window == "60m" else timedelta(hours=24)
        since = (now - delta).strftime("%Y-%m-%dT%H:%M:%SZ")
        metrics = self.metrics_for_device(device_id)

        if device_id == self.LOCAL_DEVICE_ID:
            rows = self._csv_logger.read_rows(since_utc=since)
            series = {metric: [] for metric in METRIC_FIELDS}
            timestamps: List[str] = []
            for row in rows:
                timestamps.append(row["timestamp"])
                for metric in METRIC_FIELDS:
                    series[metric].append(float(row[metric]))
            latest = self.get_latest()
            latest_payload = latest.to_api_dict() if latest else None
        else:
            if self._remote_logger is None:
                raise ValueError("Indoor ingest logger is not configured")
            uid = self._indoor_uid(device_id)
            payload = self._remote_logger.history_for_uid(uid, since_utc=since)
            timestamps = payload["timestamps"]
            series = {
                key: [
                    None if (isinstance(value, float) and math.isnan(value)) else value
                    for value in values
                ]
                for key, values in payload["series"].items()
            }
            latest_payload = payload["latest"]

        return {
            "window": window,
            "device_id": device_id,
            "metrics": metrics,
            "timestamps": timestamps,
            "series": series,
            "latest": latest_payload,
            "version": self.get_version(),
        }

    @staticmethod
    def _indoor_uid(device_id: str) -> str:
        if not device_id.startswith("indoor:"):
            raise ValueError(f"Unknown device id: {device_id}")
        uid = device_id.split(":", 1)[1]
        if not uid:
            raise ValueError(f"Invalid indoor device id: {device_id}")
        return uid
