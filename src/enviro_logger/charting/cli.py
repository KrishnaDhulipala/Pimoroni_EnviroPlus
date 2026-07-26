from __future__ import annotations

import argparse
from pathlib import Path
from typing import List, Optional, Sequence

import matplotlib.pyplot as plt

from enviro_logger.charting.aggregator import INTERVALS, DataAggregator
from enviro_logger.config import ConfigLoader
from enviro_logger.logutil.csv_logger import CsvDataLogger
from enviro_logger.models import METRIC_FIELDS, METRIC_LABELS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enviro-chart",
        description="Chart Enviro+ CSV history at minute/hourly/daily/weekly intervals.",
    )
    parser.add_argument(
        "--interval",
        choices=INTERVALS,
        required=True,
        help="Aggregation interval",
    )
    parser.add_argument(
        "--metric",
        choices=[*METRIC_FIELDS, "all"],
        default="all",
        help="Metric to chart (default: all)",
    )
    parser.add_argument(
        "--plot",
        choices=("line", "box"),
        default="line",
        help="line uses mean series; box uses box-and-whisker (hourly+)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output PNG path (default under charts/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional path to config.yaml",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    config = ConfigLoader(config_path=args.config).load()
    csv_logger = CsvDataLogger(config)
    rows = csv_logger.read_rows()
    aggregator = DataAggregator(rows)

    metrics: List[str]
    if args.metric == "all":
        metrics = list(METRIC_FIELDS)
    else:
        metrics = [args.metric]

    if args.plot == "box" and args.interval == "minute":
        raise SystemExit("Box plots require hourly, daily, or weekly intervals")

    charts_dir = config.resolve_path(config.paths.charts_dir)
    charts_dir.mkdir(parents=True, exist_ok=True)
    output = args.output or charts_dir / f"{args.interval}_{args.plot}_{args.metric}.png"

    figure_height = max(3.5, 2.2 * len(metrics))
    fig, axes = plt.subplots(len(metrics), 1, figsize=(11, figure_height), sharex=True)
    if len(metrics) == 1:
        axes = [axes]

    for axis, metric in zip(axes, metrics):
        stats = aggregator.aggregate(metric, args.interval)
        label, unit = METRIC_LABELS[metric]
        if not stats:
            axis.set_title(f"{label} ({unit}) — no data")
            continue

        if args.plot == "line":
            xs = [item.group for item in stats]
            means = [item.mean for item in stats]
            medians = [item.median for item in stats]
            q1 = [item.q1 for item in stats]
            q3 = [item.q3 for item in stats]
            axis.plot(xs, means, label="mean", color="#1f6f5b", linewidth=2)
            axis.plot(xs, medians, label="median", color="#c45c26", linewidth=1.5)
            axis.fill_between(xs, q1, q3, color="#1f6f5b", alpha=0.15, label="IQR")
            axis.legend(loc="upper right", fontsize=8)
        else:
            axis.boxplot(
                [item.values for item in stats],
                tick_labels=[item.group[5:16] for item in stats],
                showfliers=False,
            )
            axis.tick_params(axis="x", labelrotation=45)

        axis.set_ylabel(f"{label} ({unit})")
        axis.grid(True, axis="y", alpha=0.3)
        if args.plot == "line" and len(stats) > 12:
            tick_indexes = list(range(0, len(stats), max(1, len(stats) // 8)))
            axis.set_xticks([stats[i].group for i in tick_indexes])
            axis.tick_params(axis="x", labelrotation=45)

    fig.suptitle(
        f"Enviro+ {args.interval} {args.plot} — {config.device_id}",
        fontsize=12,
    )
    fig.tight_layout()
    fig.savefig(output, dpi=140)
    plt.close(fig)
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
