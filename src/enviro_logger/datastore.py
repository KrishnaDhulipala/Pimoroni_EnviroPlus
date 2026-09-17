from __future__ import annotations

import math
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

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

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _norm_ts(value: str) -> str:
    """Normalize timestamps for lexicographic compare (handles ' ' vs 'T')."""
    text = str(value).strip().replace(" ", "T")
    if not text:
        return text
    if text.endswith("Z") or "+" in text[10:] or text.count("-") > 2:
        return text
    return text + "Z"


class DataStore:
    """Thread-safe latest readings + CSV-backed history for local and indoor devices."""

    LOCAL_DEVICE_ID = "local"
    WINDOWS = {"60m", "24h", "daily", "weekly"}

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

    def history(
        self,
        window: str,
        device_id: str = LOCAL_DEVICE_ID,
        *,
        start: Optional[str] = None,
        end: Optional[str] = None,
    ) -> dict:
        if window not in self.WINDOWS:
            raise ValueError("window must be one of: 60m, 24h, daily, weekly")

        since, until, range_meta = self._resolve_range(window, start=start, end=end)
        metrics = self.metrics_for_device(device_id)

        if device_id == self.LOCAL_DEVICE_ID:
            rows = self._csv_logger.read_rows(since_utc=since, until_utc=until)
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
            payload = self._remote_logger.history_for_uid(
                uid, since_utc=since, until_utc=until
            )
            timestamps = payload["timestamps"]
            series = {
                key: [
                    None if (isinstance(value, float) and math.isnan(value)) else value
                    for value in values
                ]
                for key, values in payload["series"].items()
            }
            latest_payload = payload["latest"]

        # Weekly ranges can be dense; aggregate to hourly means for readability.
        if window == "weekly" and timestamps:
            timestamps, series = self._aggregate_hourly(timestamps, series)

        return {
            "window": window,
            "device_id": device_id,
            "metrics": metrics,
            "timestamps": timestamps,
            "series": series,
            "latest": latest_payload,
            "version": self.get_version(),
            "range": range_meta,
        }

    def _resolve_range(
        self,
        window: str,
        *,
        start: Optional[str],
        end: Optional[str],
    ) -> Tuple[str, Optional[str], dict]:
        now = datetime.now(timezone.utc)
        if window == "60m":
            since = (now - timedelta(minutes=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
            return since, None, {"start": None, "end": None, "mode": "rolling"}
        if window == "24h":
            since = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
            return since, None, {"start": None, "end": None, "mode": "rolling"}

        today = now.strftime("%Y-%m-%d")
        if window == "daily":
            day = start or end or today
            self._validate_date(day)
            since = f"{day}T00:00:00Z"
            until = f"{day}T23:59:59Z"
            return since, until, {"start": day, "end": day, "mode": "daily"}

        # weekly
        end_day = end or today
        self._validate_date(end_day)
        if start:
            self._validate_date(start)
            start_day = start
        else:
            end_dt = datetime.strptime(end_day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            start_day = (end_dt - timedelta(days=6)).strftime("%Y-%m-%d")
        if start_day > end_day:
            raise ValueError("start date must be on or before end date")
        # Cap weekly selection to 31 days to protect the UI.
        start_dt = datetime.strptime(start_day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end_dt = datetime.strptime(end_day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if (end_dt - start_dt).days > 30:
            raise ValueError("weekly range cannot exceed 31 days")
        since = f"{start_day}T00:00:00Z"
        until = f"{end_day}T23:59:59Z"
        return since, until, {"start": start_day, "end": end_day, "mode": "weekly"}

    @staticmethod
    def _validate_date(value: str) -> None:
        if not _DATE_RE.match(value):
            raise ValueError(f"Invalid date '{value}', expected YYYY-MM-DD")
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"Invalid date '{value}'") from exc

    @staticmethod
    def _aggregate_hourly(
        timestamps: List[str], series: dict
    ) -> Tuple[List[str], dict]:
        buckets: dict[str, dict[str, list]] = {}
        order: List[str] = []
        for index, ts in enumerate(timestamps):
            norm = _norm_ts(ts)
            hour_key = norm[:13] + ":00:00Z" if len(norm) >= 13 else norm
            if hour_key not in buckets:
                buckets[hour_key] = {key: [] for key in series}
                order.append(hour_key)
            for key, values in series.items():
                value = values[index]
                if value is None:
                    continue
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    continue
                if math.isnan(number):
                    continue
                buckets[hour_key][key].append(number)

        out_series = {key: [] for key in series}
        for hour_key in order:
            for key in series:
                values = buckets[hour_key][key]
                out_series[key].append(
                    sum(values) / len(values) if values else None
                )
        return order, out_series

    @staticmethod
    def _indoor_uid(device_id: str) -> str:
        if not device_id.startswith("indoor:"):
            raise ValueError(f"Unknown device id: {device_id}")
        uid = device_id.split(":", 1)[1]
        if not uid:
            raise ValueError(f"Invalid indoor device id: {device_id}")
        return uid
