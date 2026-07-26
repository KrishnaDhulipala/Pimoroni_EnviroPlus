from __future__ import annotations

from typing import Dict, List, Sequence

import numpy as np
import pandas as pd

from enviro_logger.models import METRIC_FIELDS
from dataclasses import dataclass


INTERVALS = ("minute", "hourly", "daily", "weekly")


@dataclass
class AggregateStats:
    group: str
    count: int
    mean: float
    median: float
    q1: float
    q3: float
    min: float
    max: float
    values: List[float]


class DataAggregator:
    """Aggregate minute CSV samples for charting intervals."""

    def __init__(self, rows: Sequence[dict]) -> None:
        self._frame = self._to_frame(rows)

    @staticmethod
    def _to_frame(rows: Sequence[dict]) -> pd.DataFrame:
        if not rows:
            return pd.DataFrame(columns=["timestamp", *METRIC_FIELDS])
        frame = pd.DataFrame(list(rows))
        frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
        for metric in METRIC_FIELDS:
            frame[metric] = pd.to_numeric(frame[metric], errors="coerce")
        return frame.sort_values("timestamp")

    def aggregate(self, metric: str, interval: str) -> List[AggregateStats]:
        if metric not in METRIC_FIELDS:
            raise ValueError(f"Unknown metric: {metric}")
        if interval not in INTERVALS:
            raise ValueError(f"Unknown interval: {interval}")
        if self._frame.empty:
            return []

        frame = self._frame[["timestamp", metric]].dropna()
        if frame.empty:
            return []

        if interval == "minute":
            stats: List[AggregateStats] = []
            for timestamp, row in frame.set_index("timestamp").iterrows():
                value = float(row[metric])
                stats.append(
                    AggregateStats(
                        group=timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        count=1,
                        mean=value,
                        median=value,
                        q1=value,
                        q3=value,
                        min=value,
                        max=value,
                        values=[value],
                    )
                )
            return stats

        buckets: Dict[str, List[float]] = {}
        for timestamp, value in zip(frame["timestamp"], frame[metric]):
            if interval == "hourly":
                key = timestamp.floor("h").strftime("%Y-%m-%dT%H:%M:%SZ")
            elif interval == "daily":
                key = timestamp.floor("D").strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                week_start = timestamp.to_period("W-MON").start_time
                if week_start.tzinfo is None:
                    week_start = week_start.tz_localize("UTC")
                else:
                    week_start = week_start.tz_convert("UTC")
                key = week_start.strftime("%Y-%m-%dT%H:%M:%SZ")
            buckets.setdefault(key, []).append(float(value))

        results: List[AggregateStats] = []
        for key in sorted(buckets.keys()):
            values = np.asarray(buckets[key], dtype=float)
            results.append(
                AggregateStats(
                    group=key,
                    count=int(values.size),
                    mean=float(np.mean(values)),
                    median=float(np.median(values)),
                    q1=float(np.percentile(values, 25)),
                    q3=float(np.percentile(values, 75)),
                    min=float(np.min(values)),
                    max=float(np.max(values)),
                    values=values.tolist(),
                )
            )
        return results
