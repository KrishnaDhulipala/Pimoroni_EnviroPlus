# Enviro+ Logger (PIM458)

Python logger for a Pimoroni Enviro+ on Raspberry Pi 4+ (no PMS5003).

- Samples sensors once per minute
- Writes daily UTC CSV files
- Shows one metric at a time on the onboard LCD (proximity cycles pages + sparkline)
- Serves a 4:3 monitor dashboard with per-metric charts and 60m / 24h / Daily / Weekly windows
- Accepts **PIM638 Enviro Indoor** uploads via custom HTTP ingest endpoint
- Chart CLI with mean / median / quartiles and box plots
- Daily rolling app/error logs and 60-day retention
- BigQuery upload deferred (stub only)

## Spec

Approved product/technical spec and future backlog: [`docs/SPEC.md`](docs/SPEC.md).

## Layout

```
enviro_logger/
  config/config.yaml
  data/csv/                 # Enviro+ YYYY-MM-DD.csv
  data/csv/enviro_indoor/   # PIM638 ingest YYYY-MM-DD.csv
  logs/app/                 # daily app logs
  logs/error/               # daily error logs
  charts/                   # CLI PNG output
  scripts/                  # dashboard + systemd helpers
  systemd/                  # unit files
  src/enviro_logger/        # OOP package
```

## 1. Enable Pi interfaces

```bash
sudo raspi-config nonint do_i2c 0
sudo raspi-config nonint do_spi 0
sudo reboot
```

Add your user to hardware groups if needed:

```bash
sudo usermod -aG i2c,spi,gpio dksis
# Log out and back in (or reboot) after changing groups.
```

After reboot, confirm that `/dev/i2c-1` and `/dev/spidev*` exist. The
application initializes the sensors at startup and will fail immediately if
I2C is disabled.

## 2. Create virtualenv (no system-level pip installs)

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

## 3. Configure

Edit `config/config.yaml` if needed. Shipped settings:

- `device_id`: `Rasp4Env+`
- `location`: `Living Room`
- `sampling.interval_seconds: 60` is present for future configurability; the
  current loop samples once per UTC minute boundary regardless of this value
- temperature compensation factor `2.25` (old-code standard)
- `web.host`: `0.0.0.0` (LAN-reachable for PIM638); if omitted, the code
  falls back to `127.0.0.1`
- ingest path: `/api/enviro/ingest`

## 4. Run manually

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
.venv/bin/enviro-logger
```

Monitor UI: [http://127.0.0.1:8080/](http://127.0.0.1:8080/)

The installed entry point is `enviro_logger.app:main`. This equivalent command
is useful for troubleshooting:

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
.venv/bin/python -m enviro_logger.app
```

The package-level equivalent is `.venv/bin/python -m enviro_logger`.

### Open dashboard manually

```bash
./scripts/open_dashboard.sh          # normal browser / xdg-open
./scripts/open_dashboard.sh kiosk    # fullscreen Chromium
```

## 5. systemd service

```bash
chmod +x scripts/*.sh
sudo ./scripts/install_systemd.sh
```

Optional kiosk on graphical boot:

```bash
sudo ./scripts/install_systemd.sh --with-kiosk
```

Useful commands:

```bash
sudo systemctl status enviro-logger
sudo journalctl -u enviro-logger -f
sudo systemctl start enviro-logger
sudo systemctl restart enviro-logger
sudo systemctl stop enviro-logger
sudo systemctl disable enviro-kiosk   # if installed
```

The supplied unit is configured for user `dksis`, project path
`/home/dksis/Source/Pimoroni/enviro_logger`, and `.venv`. Update the unit if
the project is installed elsewhere.

## 6. Monitor dashboard

- Device selector: local Enviro+ plus each Indoor device (`indoor:<uid>`)
- One independent line chart per metric
- Layout: **All** or **Accordion**
- Windows: rolling **60m**, rolling **24h**, one UTC **Daily** date, or a
  selectable **Weekly** date range
- Weekly ranges are limited to 31 days and returned as hourly means
- Temperature display can switch between °C and °F; CSV/API storage remains °C
- Device, window, layout, and temperature preferences are stored in the browser
- Sample markers are shown when a series has at most 180 points

## 7. Chart CLI

```bash
source .venv/bin/activate
enviro-chart --interval minute --metric temperature_c
enviro-chart --interval hourly --plot line --metric all
enviro-chart --interval daily --plot box --metric humidity_pct
enviro-chart --interval weekly --plot box --metric all
```

PNGs are written under `charts/` unless `--output` is set.

Hourly / daily / weekly aggregations include **mean, median, Q1, Q3** (box plots use the raw minute values in each bucket).

## 8. Data & logs

| Kind | Path | Policy |
|------|------|--------|
| Enviro+ CSV | `data/csv/YYYY-MM-DD.csv` | one row / minute, UTC |
| PIM638 CSV | `data/csv/enviro_indoor/YYYY-MM-DD.csv` | HTTP ingest rows, UTC |
| App log | `logs/app/` | INFO/WARNING, UTC daily rotate, 60 backups |
| Error log | `logs/error/` | ERROR+, UTC daily rotate, 60 backups |

Retention purge runs on startup and at approximately 00:05 UTC daily. It
recursively covers both local and Indoor CSV files and removes files by
modification time after 60 days. Rotation can retain the active log plus up to
60 rotated backups.

## 9. PIM638 Enviro Indoor HTTP ingest

Compatible with Pimoroni Enviro [custom HTTP endpoint](https://github.com/pimoroni/enviro/blob/main/documentation/destinations/custom-http-endpoint.md).

On the Enviro board provisioning / destination settings:

- URL: `http://<pi-lan-ip>:8080/api/enviro/ingest`
- Optional HTTP Basic username/password (set both in `config.yaml` under `ingest.basic_auth`)

Example payload (Indoor readings):

```json
{
  "nickname": "living-indoor",
  "model": "indoor",
  "uid": "e6614c775b8c4035",
  "timestamp": "2026-07-26T23:30:00Z",
  "readings": {
    "temperature": 22.11,
    "humidity": 55.42,
    "pressure": 997.16,
    "gas_resistance": 36551,
    "aqi": 13.1,
    "luminance": 35,
    "color_temperature": 4581,
    "voltage": 4.035
  }
}
```

Successful responses use **HTTP 202** so the board clears its cached reading.
Both `/api/enviro/ingest` and `/api/enviro/ingest/` are accepted. The endpoint
accepts a single payload or a JSON list, tolerates JSON sent with a missing or
incorrect content type, and also recognizes nested and flattened reading
payloads. Missing `nickname`, `model`, or `uid` values are stored as `unknown`,
`indoor`, and `unknown`.

Empty or malformed JSON returns HTTP 400, validation failures return 422, and
CSV write failures return 500. Ingest diagnostics record the client, path,
content type, body size, and first 500 decoded body bytes in the app log.

The CSV includes a `voltage` column, but current Pimoroni Enviro firmware may
omit `readings.voltage` because its battery-voltage measurement is disabled
upstream for stability. In that case the logger intentionally stores an empty
voltage value; it does not calculate one.

Manual test:

```bash
curl -sS -X POST http://127.0.0.1:8080/api/enviro/ingest \
  -H 'Content-Type: application/json' \
  -d @- <<'EOF'
{"nickname":"living-indoor","model":"indoor","uid":"test","timestamp":"2026-07-26T23:30:00Z","readings":{"temperature":22.1,"humidity":55.0,"pressure":997.0,"gas_resistance":36000,"aqi":12,"luminance":30,"color_temperature":4500,"voltage":4.0}}
EOF
```

## 10. HTTP API

| Method | URL | Purpose |
|--------|-----|---------|
| GET | `/` | Dashboard |
| GET | `/definitions` | Metric and control definitions |
| GET | `/api/devices` | Local and discovered Indoor devices |
| GET | `/api/latest?device=` | Latest reading for a device |
| GET | `/api/history?window=&device=&start=&end=` | 60m, 24h, daily, or weekly history |
| GET | `/api/health` | Process and ingest status |
| POST | `/api/enviro/ingest` | Indoor JSON ingest |

For `daily` and `weekly`, dates use `YYYY-MM-DD` in UTC. Daily uses one date;
weekly accepts `start` and `end` and is capped at 31 inclusive days.

Indoor latest values are loaded from CSV. The local latest value is held in
memory and is `null` only during the short startup interval before the first
sensor sample completes.

## 11. BigQuery

Not implemented yet. `BigQueryUploader` is a stub hook called after each Enviro+ CSV write.

## 12. LCD usage

Wave a hand near the light/proximity sensor to cycle:

temperature → pressure → humidity → light → oxidised → reduced → nh3
