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


def _norm_ts(value: str) -> str:
    text = str(value).strip().replace(" ", "T")
    if not text:
        return text
    if text.endswith("Z") or "+" in text[10:] or text.count("-") > 2:
        return text
    return text + "Z"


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
        day = self._day_from_timestamp(payload.timestamp)
        path = self._csv_dir / f"{day}.csv"
        is_new = not path.exists()
        row = self._to_row(payload)
        with path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(ENVIRO_INDOOR_CSV_COLUMNS))
            if is_new:
                writer.writeheader()
            writer.writerow(row)
            handle.flush()
        self._logger.info(
            "Ingested Enviro reading nickname=%s model=%s uid=%s -> %s",
            payload.nickname,
            payload.model,
            payload.uid,
            path,
        )
        return path

    def list_files(self) -> List[Path]:
        return sorted(self._csv_dir.glob("*.csv"))

    def read_rows(
        self,
        *,
        uid: Optional[str] = None,
        since_utc: Optional[str] = None,
        until_utc: Optional[str] = None,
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
                    ts = _norm_ts(row.get("timestamp", ""))
                    if since_utc and ts < _norm_ts(since_utc):
                        continue
                    if until_utc and ts > _norm_ts(until_utc):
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
            ts = _norm_ts(row.get("timestamp", ""))
            short_uid = uid if len(uid) <= 12 else f"{uid[:8]}..."
            prev = devices.get(uid)
            last_seen = ts
            if prev and prev.get("last_seen") and prev["last_seen"] > last_seen:
                last_seen = prev["last_seen"]
            devices[uid] = {
                "id": f"indoor:{uid}",
                "kind": "indoor",
                "uid": uid,
                "nickname": nickname,
                "model": model,
                "label": f"{nickname} / {short_uid}",
                "source": row.get("source") or "pim638_http",
                "last_seen": last_seen,
            }

        # Most recently seen first; keep legacy uid=unknown at the end.
        items = sorted(
            devices.values(),
            key=lambda item: item.get("last_seen") or "",
            reverse=True,
        )
        items.sort(key=lambda item: item["uid"] == "unknown")
        return items
    def latest_for_uid(self, uid: str) -> Optional[dict]:
        rows = self.read_rows(uid=uid)
        if not rows:
            return None
        return self._row_to_latest(rows[-1])

    def history_for_uid(
        self,
        uid: str,
        *,
        since_utc: Optional[str] = None,
        until_utc: Optional[str] = None,
    ) -> dict:
        rows = self.read_rows(uid=uid, since_utc=since_utc, until_utc=until_utc)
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
    def _day_from_timestamp(timestamp: str) -> str:
        text = str(timestamp).strip()
        if len(text) >= 10 and text[4] == "-" and text[7] == "-":
            return text[:10]
        raise ValueError(f"Invalid timestamp for daily file: {timestamp}")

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
