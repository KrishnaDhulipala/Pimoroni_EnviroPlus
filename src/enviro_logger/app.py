from __future__ import annotations

import logging
import signal
import threading
import time
from typing import Optional

import uvicorn

from enviro_logger.config import AppConfig, ConfigLoader, utc_now
from enviro_logger.datastore import DataStore
from enviro_logger.display.lcd import LcdDisplay
from enviro_logger.ingest.remote_csv import EnviroRemoteCsvLogger
from enviro_logger.logutil.app_logging import LoggingSetup
from enviro_logger.logutil.csv_logger import CsvDataLogger
from enviro_logger.logutil.retention import RetentionManager
from enviro_logger.sensors.suite import SensorSuite
from enviro_logger.upload.bigquery import BigQueryUploader
from enviro_logger.web.app import create_web_app


class EnviroApp:
    """Orchestrates sampling, LCD, CSV logging, retention, and monitor web UI."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._logger = logging.getLogger("enviro.app")
        self._stop = threading.Event()
        self._csv_logger = CsvDataLogger(config)
        self._remote_logger = EnviroRemoteCsvLogger(config)
        self._store = DataStore(config, self._csv_logger, self._remote_logger)
        self._sensors = SensorSuite(config)
        self._lcd = LcdDisplay(config)
        self._retention = RetentionManager(config)
        self._uploader = BigQueryUploader()
        self._last_sample_minute: Optional[str] = None
        self._web_thread: Optional[threading.Thread] = None

    def run(self) -> None:
        LoggingSetup(self._config).configure()
        self._logger.info(
            "Starting EnviroApp device_id=%s location=%s",
            self._config.device_id,
            self._config.location,
        )
        self._retention.purge_once()
        self._retention.start_daily_schedule()
        self._start_web_server()
        self._install_signal_handlers()

        try:
            while not self._stop.is_set():
                self._loop_once()
                self._stop.wait(0.25)
        finally:
            self._retention.stop()
            self._logger.info("EnviroApp stopped")

    def _loop_once(self) -> None:
        try:
            proximity = self._sensors.get_proximity()
            self._lcd.handle_proximity(proximity)

            minute_key = utc_now().strftime("%Y-%m-%dT%H:%M")
            if minute_key != self._last_sample_minute:
                reading = self._sensors.read()
                self._csv_logger.write(reading)
                self._store.set_latest(reading)
                self._lcd.update_reading(reading)
                self._uploader.record_for_upload(reading)
                self._last_sample_minute = minute_key
                self._logger.info(
                    "Sample %s temp=%.2fC hum=%.1f%%",
                    reading.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    reading.temperature_c,
                    reading.humidity_pct,
                )

            self._lcd.render()
        except Exception:
            logging.getLogger("enviro.error").exception("Main loop failure")
            time.sleep(1.0)

    def _start_web_server(self) -> None:
        app = create_web_app(self._config, self._store, self._remote_logger)
        host = self._config.web.host
        port = self._config.web.port

        def _serve() -> None:
            # Preserve app LoggingSetup handlers; do not let uvicorn reset logging.
            uvicorn.run(
                app,
                host=host,
                port=port,
                log_level="warning",
                log_config=None,
            )

        self._web_thread = threading.Thread(target=_serve, name="web", daemon=True)
        self._web_thread.start()
        self._logger.info("Monitor UI at http://%s:%s/", host, port)
        if self._config.ingest.enabled:
            self._logger.info(
                "Enviro ingest POST http://%s:%s%s -> %s",
                host,
                port,
                self._config.ingest.path,
                self._remote_logger.csv_dir,
            )

    def _install_signal_handlers(self) -> None:
        def _handle(signum, _frame) -> None:
            self._logger.info("Signal %s received; shutting down", signum)
            self._stop.set()

        signal.signal(signal.SIGINT, _handle)
        signal.signal(signal.SIGTERM, _handle)


def main() -> int:
    config = ConfigLoader().load()
    EnviroApp(config).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
