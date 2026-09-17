from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Iterable, List, Optional

from enviro_logger.config import AppConfig
from enviro_logger.models import CSV_COLUMNS, SensorReading


def _norm_ts(value: str) -> str:
    text = str(value).strip().replace(" ", "T")
    if not text:
        return text
    if text.endswith("Z") or "+" in text[10:] or text.count("-") > 2:
        return text
    return text + "Z"


class CsvDataLogger:
    """Append minute sensor readings to daily CSV files."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._csv_dir = config.resolve_path(config.paths.csv_dir)
        self._csv_dir.mkdir(parents=True, exist_ok=True)
        self._logger = logging.getLogger("enviro.app")

    def write(self, reading: SensorReading) -> Path:
        path = self._csv_dir / f"{reading.timestamp.strftime('%Y-%m-%d')}.csv"
        is_new = not path.exists()
        with path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS))
            if is_new:
                writer.writeheader()
            writer.writerow(reading.to_csv_row())
        self._logger.info("Wrote CSV row to %s", path.name)
        return path

    def list_files(self) -> List[Path]:
        return sorted(self._csv_dir.glob("*.csv"))

    def read_rows(
        self,
        *,
        limit: Optional[int] = None,
        since_utc: Optional[str] = None,
        until_utc: Optional[str] = None,
    ) -> List[dict]:
        rows: List[dict] = []
        for path in self.list_files():
            with path.open("r", encoding="utf-8", newline="") as handle:
                # Skip leading blank lines so DictReader finds the header.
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
                    ts = _norm_ts(row.get("timestamp", ""))
                    if since_utc and ts < _norm_ts(since_utc):
                        continue
                    if until_utc and ts > _norm_ts(until_utc):
                        continue
                    rows.append(row)
        if limit is not None and limit >= 0:
            rows = rows[-limit:]
        return rows

    def iter_metric_series(
        self,
        metric: str,
        *,
        since_utc: Optional[str] = None,
    ) -> Iterable[tuple[str, float]]:
        for row in self.read_rows(since_utc=since_utc):
            yield row["timestamp"], float(row[metric])
