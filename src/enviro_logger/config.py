from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml


def project_root() -> Path:
    """Return the enviro_logger project root (contains config/, data/, src/)."""
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class SamplingConfig:
    interval_seconds: int = 60


@dataclass(frozen=True)
class TemperatureConfig:
    compensation_factor: float = 2.25
    cpu_temp_samples: int = 5


@dataclass(frozen=True)
class PathsConfig:
    csv_dir: Path
    app_log_dir: Path
    error_log_dir: Path
    charts_dir: Path


@dataclass(frozen=True)
class RetentionConfig:
    days: int = 60


@dataclass(frozen=True)
class LcdConfig:
    port: int = 0
    cs: int = 1
    dc: str = "GPIO9"
    backlight: str = "GPIO12"
    rotation: int = 270
    spi_speed_hz: int = 10_000_000


@dataclass(frozen=True)
class DisplayConfig:
    proximity_threshold: int = 1500
    proximity_debounce_seconds: float = 0.5
    lcd: LcdConfig = LcdConfig()


@dataclass(frozen=True)
class WebConfig:
    host: str = "127.0.0.1"
    port: int = 8080


@dataclass(frozen=True)
class IngestAuthConfig:
    username: str = ""
    password: str = ""

    @property
    def enabled(self) -> bool:
        return bool(self.username and self.password)


@dataclass(frozen=True)
class IngestConfig:
    enabled: bool = True
    path: str = "/api/enviro/ingest"
    csv_subdir: str = "enviro_indoor"
    basic_auth: IngestAuthConfig = IngestAuthConfig()


@dataclass(frozen=True)
class LoggingConfig:
    app_basename: str = "enviro_app"
    error_basename: str = "enviro_error"


@dataclass(frozen=True)
class AppConfig:
    device_id: str
    location: str
    sampling: SamplingConfig
    temperature: TemperatureConfig
    paths: PathsConfig
    retention: RetentionConfig
    display: DisplayConfig
    web: WebConfig
    ingest: IngestConfig
    logging: LoggingConfig
    root: Path

    def resolve_path(self, path: Path) -> Path:
        if path.is_absolute():
            return path
        return (self.root / path).resolve()


class ConfigLoader:
    """Load and validate YAML application configuration."""

    def __init__(self, config_path: Optional[Path] = None, root: Optional[Path] = None) -> None:
        self.root = root or project_root()
        self.config_path = config_path or (self.root / "config" / "config.yaml")

    def load(self) -> AppConfig:
        raw = self._read_yaml(self.config_path)
        paths_raw = raw.get("paths", {})
        display_raw = raw.get("display", {})
        lcd_raw = display_raw.get("lcd", {})
        ingest_raw = raw.get("ingest", {})
        auth_raw = ingest_raw.get("basic_auth", {})

        paths = PathsConfig(
            csv_dir=Path(paths_raw.get("csv_dir", "data/csv")),
            app_log_dir=Path(paths_raw.get("app_log_dir", "logs/app")),
            error_log_dir=Path(paths_raw.get("error_log_dir", "logs/error")),
            charts_dir=Path(paths_raw.get("charts_dir", "charts")),
        )
        lcd = LcdConfig(
            port=int(lcd_raw.get("port", 0)),
            cs=int(lcd_raw.get("cs", 1)),
            dc=str(lcd_raw.get("dc", "GPIO9")),
            backlight=str(lcd_raw.get("backlight", "GPIO12")),
            rotation=int(lcd_raw.get("rotation", 270)),
            spi_speed_hz=int(lcd_raw.get("spi_speed_hz", 10_000_000)),
        )
        sampling_raw = raw.get("sampling", {})
        temperature_raw = raw.get("temperature", {})
        retention_raw = raw.get("retention", {})
        web_raw = raw.get("web", {})
        logging_raw = raw.get("logging", {})
        ingest = IngestConfig(
            enabled=bool(ingest_raw.get("enabled", True)),
            path=str(ingest_raw.get("path", "/api/enviro/ingest")),
            csv_subdir=str(ingest_raw.get("csv_subdir", "enviro_indoor")),
            basic_auth=IngestAuthConfig(
                username=str(auth_raw.get("username", "")),
                password=str(auth_raw.get("password", "")),
            ),
        )

        config = AppConfig(
            device_id=str(raw.get("device_id", "Rasp4Env+")),
            location=str(raw.get("location", "")),
            sampling=SamplingConfig(
                interval_seconds=int(sampling_raw.get("interval_seconds", 60)),
            ),
            temperature=TemperatureConfig(
                compensation_factor=float(temperature_raw.get("compensation_factor", 2.25)),
                cpu_temp_samples=int(temperature_raw.get("cpu_temp_samples", 5)),
            ),
            paths=paths,
            retention=RetentionConfig(days=int(retention_raw.get("days", 60))),
            display=DisplayConfig(
                proximity_threshold=int(display_raw.get("proximity_threshold", 1500)),
                proximity_debounce_seconds=float(
                    display_raw.get("proximity_debounce_seconds", 0.5)
                ),
                lcd=lcd,
            ),
            web=WebConfig(
                host=str(web_raw.get("host", "127.0.0.1")),
                port=int(web_raw.get("port", 8080)),
            ),
            ingest=ingest,
            logging=LoggingConfig(
                app_basename=str(logging_raw.get("app_basename", "enviro_app")),
                error_basename=str(logging_raw.get("error_basename", "enviro_error")),
            ),
            root=self.root,
        )
        self._ensure_directories(config)
        return config

    @staticmethod
    def _read_yaml(path: Path) -> dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"Config not found: {path}")
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        if not isinstance(data, dict):
            raise ValueError(f"Config root must be a mapping: {path}")
        return data

    def _ensure_directories(self, config: AppConfig) -> None:
        for relative in (
            config.paths.csv_dir,
            config.paths.csv_dir / config.ingest.csv_subdir,
            config.paths.app_log_dir,
            config.paths.error_log_dir,
            config.paths.charts_dir,
        ):
            config.resolve_path(relative).mkdir(parents=True, exist_ok=True)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def config_as_dict(config: AppConfig) -> dict[str, Any]:
    """Serialize config for debugging (paths as strings)."""
    payload = asdict(config)
    payload["root"] = str(config.root)
    for key in ("csv_dir", "app_log_dir", "error_log_dir", "charts_dir"):
        payload["paths"][key] = str(payload["paths"][key])
    return payload
