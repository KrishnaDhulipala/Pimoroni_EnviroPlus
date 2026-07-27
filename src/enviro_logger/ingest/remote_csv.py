from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from enviro_logger.config import AppConfig
from enviro_logger.ingest.models import (
    ENVIRO_INDOOR_CSV_COLUMNS,
    INDOOR_READING_KEYS,
    EnviroHttpPayload,
)


class EnviroRemoteCsvLogger:
    """Append and read Pimoroni Enviro HTTP ingest payloads (daily CSV)."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._logger = logging.getLogger("enviro.app")
        self._csv_dir = config.resolve_path(
            config.paths.csv_dir / config.ingest.csv_subdir
        )
        self._csv_dir.mkdir(parents=True, exist_ok=True)

    @property
    def csv_dir(self) -> Path:
        return self._csv_dir

    def write(self, payload: EnviroHttpPayload) -> Path:
        day = payload.timestamp[:10]
        if len(day) != 10:
            raise ValueError(f"Invalid timestamp for daily file: {payload.timestamp}")
        path = self._csv_dir / f"{day}.csv"
        is_new = not path.exists()
        row = self._to_row(payload)
        with path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(ENVIRO_INDOOR_CSV_COLUMNS))
            if is_new:
                writer.writeheader()
            writer.writerow(row)
        self._logger.info(
            "Ingested Enviro reading nickname=%s model=%s -> %s",
            payload.nickname,
            payload.model,
            path.name,
        )
        return path

    def list_files(self) -> List[Path]:
        return sorted(self._csv_dir.glob("*.csv"))

    def read_rows(
        self,
        *,
        uid: Optional[str] = None,
        since_utc: Optional[str] = None,
    ) -> List[dict]:
        rows: List[dict] = []
        for path in self.list_files():
            with path.open("r", encoding="utf-8", newline="") as handle:
                while True:
                    pos = handle.tell()
                    line = handle.readline()
                    if line == "":
                        break
                    if line.strip():
                        handle.seek(pos)
                        break
                reader = csv.DictReader(handle)
                for row in reader:
                    if not row or not row.get("timestamp"):
                        continue
                    if uid and row.get("uid") != uid:
                        continue
                    if since_utc and row.get("timestamp", "") < since_utc:
                        continue
                    rows.append(row)
        return rows

    def list_devices(self) -> List[dict]:
        """Return unique indoor devices discovered in CSV history."""
        devices: Dict[str, dict] = {}
        for row in self.read_rows():
            uid = (row.get("uid") or "").strip()
            if not uid:
                continue
            nickname = row.get("nickname") or uid
            model = row.get("model") or "indoor"
            devices[uid] = {
                "id": f"indoor:{uid}",
                "kind": "indoor",
                "uid": uid,
                "nickname": nickname,
                "model": model,
                "label": f"{nickname} ({model})",
                "source": row.get("source") or "pim638_http",
            }
        return sorted(devices.values(), key=lambda item: item["label"].lower())

    def latest_for_uid(self, uid: str) -> Optional[dict]:
        rows = self.read_rows(uid=uid)
        if not rows:
            return None
        return self._row_to_latest(rows[-1])

    def history_for_uid(self, uid: str, *, since_utc: Optional[str] = None) -> dict:
        rows = self.read_rows(uid=uid, since_utc=since_utc)
        series = {metric: [] for metric in INDOOR_READING_KEYS}
        timestamps: List[str] = []
        for row in rows:
            timestamps.append(row["timestamp"])
            for metric in INDOOR_READING_KEYS:
                raw = row.get(metric, "")
                try:
                    series[metric].append(float(raw) if raw != "" else float("nan"))
                except ValueError:
                    series[metric].append(float("nan"))
        latest = self._row_to_latest(rows[-1]) if rows else None
        return {
            "timestamps": timestamps,
            "series": series,
            "latest": latest,
        }

    @staticmethod
    def _row_to_latest(row: dict) -> dict:
        latest: dict[str, Any] = {
            "timestamp": row.get("timestamp"),
            "nickname": row.get("nickname"),
            "model": row.get("model"),
            "uid": row.get("uid"),
            "source": row.get("source"),
        }
        for metric in INDOOR_READING_KEYS:
            raw = row.get(metric, "")
            try:
                latest[metric] = float(raw) if raw != "" else None
            except ValueError:
                latest[metric] = None
        return latest

    @staticmethod
    def _format_value(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.6f}".rstrip("0").rstrip(".")
        return str(value)

    def _to_row(self, payload: EnviroHttpPayload) -> dict[str, str]:
        readings = payload.readings or {}
        row: dict[str, str] = {
            "timestamp": payload.timestamp,
            "nickname": payload.nickname,
            "model": payload.model,
            "uid": payload.uid,
            "source": "pim638_http",
        }
        for key in INDOOR_READING_KEYS:
            row[key] = self._format_value(readings.get(key))
        return row
