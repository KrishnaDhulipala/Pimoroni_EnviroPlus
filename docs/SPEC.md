# Enviro+ Logger — Product & Technical Spec

**Project path:** `/home/dksis/Source/Pimoroni/enviro_logger`  
**Hardware:**
- Raspberry Pi 4+ with Pimoroni Enviro+ (**PIM458**, no PMS5003)
- Optional remote: Pimoroni Enviro Indoor + Accessory Kit (**PIM638**) via HTTP ingest  
**Status:** Implemented behavior and future backlog  
**Language:** Python 3 (OOP)  
**Spec revision:** 2026-09-16

This document is the source of truth for current behaviour and future work. Do not change scope without confirmation.

---

## 1. Goals

1. Log Enviro+ sensor readings in Python using clear OOP structure.
2. Exclude the particle sensor (PMS5003) — not fitted.
3. Show live data on the onboard ST7735 LCD.
4. Persist minute-level CSV with UTC timestamps for later BigQuery upload.
5. Use a project virtualenv only — no system-level package installs.
6. Maintain rolling application and error logs (daily, 60-day retention).
7. Provide a charting CLI for Minute / Hourly / Daily / Weekly views.
8. Purge data and logs older than 60 days (startup + daily).
9. Run as a systemd service; document setup.
10. Show a 4:3 monitor dashboard (local web UI) with KPIs and charts, fullscreen kiosk on boot, and a manual open path.
11. Accept and log readings from **PIM638 Enviro Indoor** over a custom HTTP endpoint (Pimoroni Enviro firmware format).

---

## 2. Confirmed decisions

| Topic | Decision |
|-------|----------|
| Config | YAML (`config/config.yaml`) |
| Sampling (Enviro+) | One sample per UTC minute boundary → one CSV row; `sampling.interval_seconds` is currently not consumed |
| Temperature (storage) | CPU compensation, factor `2.25` (old combined.py standard); CSV always °C |
| Temperature (display) | Monitor UI toggle °C / °F (display-only; preference in `localStorage`) |
| Timestamps | UTC, ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`) |
| `device_id` | `Rasp4Env+` |
| `location` | `Living Room` (omit/empty only if removed from config) |
| Enviro+ CSV | One file per day: `data/csv/YYYY-MM-DD.csv` |
| PIM638 CSV | Separate daily files: `data/csv/enviro_indoor/YYYY-MM-DD.csv` |
| App/error logs | Daily rotate; keep 60 days; under `logs/app/` and `logs/error/` |
| Retention | On startup + daily at approximately 00:05 UTC; recursive under `data/csv/` |
| BigQuery | **Deferred** — stub/extension point only |
| Chart CLI | matplotlib → PNG under `charts/` (Enviro+ CSV) |
| Aggregations | Mean, median, quartiles (Q1/Q3); enough for box-and-whisker |
| Monitor charts | **One chart per metric** (independent Y scales) |
| Monitor layout | Toggle **All** (grid) vs **Accordion** (one expanded) |
| Monitor help | Hover tooltips + dedicated **Definitions** page |
| PIM638 ingest | `POST /api/enviro/ingest`; optional HTTP Basic auth |
| Web bind | Shipped config uses `0.0.0.0` (LAN-reachable); code fallback is `127.0.0.1` if omitted |
| Runtime | `enviro-logger` entry point; optional systemd + kiosk units |
| Environment | Project `.venv` only |

---

## 3. Sensors in scope

### 3.1 Local Enviro+ (PIM458)

| Sensor | Metrics | Units |
|--------|---------|--------|
| BME280 | temperature (compensated), pressure, humidity | °C (stored), hPa, % |
| LTR559 | light, proximity | Lux; proximity for LCD page change |
| MICS6814 (gas) | oxidised, reduced, nh3 | kΩ |
| PMS5003 | — | **Out of scope** |

Light reading rule (legacy behaviour): if proximity ≥ 10, store lux as `1.0` for that sample.

Gas channels are **relative resistance trends**, not calibrated ppm concentrations (see Definitions page).

### 3.2 Remote Enviro Indoor (PIM638)

Board posts via Pimoroni Enviro firmware **custom HTTP** destination. Typical Indoor readings:

| Parameter | Unit | Notes |
|-----------|------|--------|
| `temperature` | °C | BME688 |
| `humidity` | % | BME688 |
| `pressure` | hPa | BME688 |
| `gas_resistance` | Ω | BME688 gas |
| `aqi` | % | Air quality index |
| `luminance` | lux | BH1745 |
| `color_temperature` | K | BH1745 |
| `voltage` | V | Optional supply voltage; may be absent in current Pimoroni firmware |

Reference: [Enviro Indoor board docs](https://github.com/pimoroni/enviro/blob/main/documentation/boards/enviro-indoor.md), [custom HTTP endpoint](https://github.com/pimoroni/enviro/blob/main/documentation/destinations/custom-http-endpoint.md).

---

## 4. CSV schemas

### 4.1 Enviro+ (local)

Path: `data/csv/YYYY-MM-DD.csv`

| Column | Notes |
|--------|--------|
| `timestamp` | UTC |
| `device_id` | From config |
| `location` | From config |
| `temperature_c` | Compensated; always Celsius in storage |
| `pressure_hpa` | |
| `humidity_pct` | |
| `light_lux` | |
| `oxidised_kohm` | |
| `reduced_kohm` | |
| `nh3_kohm` | |

### 4.2 PIM638 / Enviro Indoor (HTTP ingest)

Path: `data/csv/enviro_indoor/YYYY-MM-DD.csv`

| Column | Notes |
|--------|--------|
| `timestamp` | From payload; ISO UTC is preferred, common space-separated timestamps are accepted |
| `nickname` | Board nickname; defaults to `unknown` |
| `model` | Board model; defaults to `indoor` |
| `uid` | Board unique id; defaults to `unknown` |
| `source` | Constant `pim638_http` |
| `temperature` | °C |
| `humidity` | % |
| `pressure` | hPa |
| `gas_resistance` | Ω |
| `aqi` | % |
| `luminance` | lux |
| `color_temperature` | K |
| `voltage` | V; empty when omitted by the board |

Enviro+ and PIM638 data are **not mixed** in the same CSV file.

---

## 5. Displays

### 5.1 Onboard LCD (ST7735)

- Mode **B**: one metric per page.
- Proximity tap/wave cycles pages.
- Sparkline history on each page (legacy style).
- Metrics order: temperature → pressure → humidity → light → oxidised → reduced → nh3.
- LCD temperature display remains in °C (monitor °C/°F toggle does not change the LCD).
- LCD shows **local Enviro+** readings only (not PIM638 ingest).

### 5.2 Default monitor (HDMI / primary display)

- Stack: local web UI (**FastAPI** + browser).
- Composition: **4:3** frame.
- Header: Enviro+ branding, `device_id`, `location`, UTC clock, °C/°F toggle, link to Definitions.
- **KPI cards** for latest values of the **selected device**.
- **Device dropdown:** switch between local Enviro+ (`local`) and each ingested PIM638 Indoor device (`indoor:<uid>`).
- Indoor device labels include a shortened UID; real UIDs are preferred over legacy `unknown` records.
- **Line charts:** one chart per metric for the selected device, independent Y scales.
- Layout / window / °C·°F toggles; prefs in `localStorage` (including selected device and window).
- Chart windows: **60m**, **24h**, **Daily** (one UTC day), **Weekly** (UTC start/end, max 31 days; hourly means).
- Point markers appear for series of up to 180 points; tooltips show the source timestamp and value.
- Dashboard visualizes both Enviro+ CSV and `enviro_indoor` CSV.

### 5.3 Definitions content

Metric/control glossary for the Enviro+ dashboard. Source: `METRIC_DEFINITIONS`, `METRIC_TIPS`, `UI_DEFINITIONS` in `src/enviro_logger/models.py`.

### 5.4 HTTP API surface

| Method | URL | Purpose |
|--------|-----|---------|
| GET | `/` | Live Enviro+ dashboard |
| GET | `/definitions` | Metric & control definitions |
| GET | `/api/devices` | List Enviro+ + indoor devices for the dropdown |
| GET | `/api/latest?device=` | Latest sample for selected device |
| GET | `/api/history?window=&device=&start=&end=` | History (`window`: `60m`\|`24h`\|`daily`\|`weekly`; `start`/`end` as `YYYY-MM-DD` for daily/weekly) |
| GET | `/api/health` | Health (includes ingest enabled/path) |
| POST | `/api/enviro/ingest` | PIM638 / Enviro Indoor ingest (**202** on success) |

Static UI assets use cache-busting query params when dashboard HTML/JS/CSS change.

Indoor latest values are read from CSV. Local latest data is in memory and can
briefly be `null` after startup until the first sensor sample completes.

---

## 6. PIM638 / Enviro Indoor HTTP ingest

### 6.1 Behaviour

- Enabled by default (`ingest.enabled: true`).
- Path configurable (`ingest.path`, default `/api/enviro/ingest`).
- Both the configured path and its trailing-slash form are registered.
- Parses JSON from the raw request body, including clients that omit or misstate `Content-Type`.
- Accepts one payload or a JSON list of payloads.
- Accepts standard nested `readings`, recognized flattened reading keys, and payloads nested under `data`, `reading`, `payload`, or `message`.
- Accepts Pimoroni Enviro JSON body:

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

- Writes one CSV row via `EnviroRemoteCsvLogger`.
- Returns **HTTP 202** so the board clears its local cache.
- Empty bodies and malformed JSON return **400**; validation failures return **422**; CSV write failures return **500**.
- Optional HTTP Basic Auth: set **both** `ingest.basic_auth.username` and `password` to enable; leave blank to disable.
- Request diagnostics log the source, path, content type, byte count, and the first 500 decoded body bytes.
- Implementation: `src/enviro_logger/ingest/`.

`voltage` remains part of the compatible schema, but current Pimoroni Enviro
firmware can omit it because upstream battery-voltage sampling is disabled for
Wi-Fi/Thonny stability. The receiver leaves the CSV field empty when absent and
does not synthesize a value.

### 6.2 Board configuration

On Enviro firmware destination settings:

- Custom HTTP URL: `http://<pi-lan-ip>:8080/api/enviro/ingest`
- Username/password if auth enabled in `config.yaml`

---

## 7. Logging & retention

| Kind | Location | Policy |
|------|----------|--------|
| Enviro+ CSV | `data/csv/` | Daily files |
| PIM638 CSV | `data/csv/enviro_indoor/` | Daily files |
| App log | `logs/app/` | INFO/WARNING, UTC daily rotate, 60 backups |
| Error log | `logs/error/` | ERROR+, UTC daily rotate, 60 backups |

Retention deletes files under CSV (**recursive**, includes `enviro_indoor/`) and log dirs older than **60 days**, based on file modification time. It runs on process start and at approximately **00:05 UTC** daily.

CSV readers skip blank leading lines and rows without a `timestamp`.

---

## 8. Chart CLI

Entry: `enviro-chart`

- Operates on **Enviro+** CSV under `data/csv/` (not PIM638 indoor CSV in this phase).
- Intervals: `minute` | `hourly` | `daily` | `weekly`
- Plots: `line` (mean / median / IQR band) or `box` (hourly+)
- Metrics: any single Enviro+ metric or `all`
- Output: PNG under `charts/` unless `--output` is set

---

## 9. Architecture (implemented)

```
enviro_logger/
  config/config.yaml
  data/csv/                  # Enviro+ daily CSV
  data/csv/enviro_indoor/    # PIM638 ingest daily CSV
  logs/app/
  logs/error/
  charts/
  docs/SPEC.md
  scripts/
  systemd/
  src/enviro_logger/
    app.py
    config.py                # includes IngestConfig
    models.py
    datastore.py
    sensors/
    display/
    logutil/
    ingest/                  # EnviroHttpPayload, EnviroRemoteCsvLogger
    web/                     # dashboard, definitions, APIs, ingest route
    charting/
    upload/                  # BigQuery stub
```

Console entry points:

- `enviro-logger` → `enviro_logger.app:main` — main process (sample + LCD + web + ingest)
- `enviro-chart` → `enviro_logger.charting.cli:main` — offline Enviro+ charts

---

## 10. Non-goals (current phase)

- PMS5003 / PM readings
- Live BigQuery upload
- System-wide pip installs for app deps
- Cloud-hosted dashboard
- Changing stored Enviro+ temperature units away from Celsius
- Mixing PIM638 rows into Enviro+ CSV
- Chart CLI for PIM638 indoor CSV (monitor UI supports indoor; CLI still Enviro+)

---

## 11. Future development backlog

Confirm before building.

### 11.1 BigQuery upload

- [ ] Config for project / dataset / table / credentials
- [ ] Upload Enviro+ and/or PIM638 CSVs
- [ ] Idempotency, failure handling, schedule
- [ ] Replace `BigQueryUploader` stub

### 11.2 Data quality & calibration

- [ ] Configurable / disableable CPU temperature compensation
- [ ] Sensor warm-up before first Enviro+ sample
- [ ] Out-of-range validation before CSV write
- [ ] Optional raw (uncompensated) temperature column

### 11.3 Dashboard / ingest UX

- [x] Per-metric charts with independent scales
- [x] All vs Accordion layout toggle
- [x] °C / °F display toggle
- [x] Tooltips + Definitions page
- [x] PIM638 HTTP ingest + separate CSV logging
- [x] Dashboard / charts for PIM638 indoor CSV (device dropdown)
- [ ] Definitions entries for Indoor metrics
- [x] Historical range picker beyond 60m / 24h (Daily + Weekly)
- [ ] Box-plot view on monitor UI
- [ ] Alert thresholds on KPI cards
- [ ] Multi-device Enviro+ support
- [ ] Offline-capable assets (no CDN)
- [ ] Deep-link KPI → definitions anchors

### 11.4 Operations

- [ ] Extend `/api/health` with last-sample age (local + last ingest)
- [ ] Prometheus metrics (optional)
- [ ] Log size caps in addition to daily rotate
- [ ] Backup/export before retention purge

### 11.5 Hardware options

- [ ] Optional PMS5003 behind config flag
- [ ] LCD brightness / backlight schedule
- [ ] LCD °C/°F parity with monitor toggle

### 11.6 Packaging & UX

- [ ] Desktop launcher for dashboard
- [ ] First-run wizard for `device_id` / `location`
- [ ] Unit tests with mocked sensors / ingest payloads

---

## 12. Runtime reference

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
.venv/bin/enviro-logger

# Equivalent module entry point
.venv/bin/python -m enviro_logger.app

# Enviro+ charts
.venv/bin/enviro-chart --interval hourly --plot line --metric all

# systemd
sudo ./scripts/install_systemd.sh
sudo ./scripts/install_systemd.sh --with-kiosk

# manual UI
./scripts/open_dashboard.sh
./scripts/open_dashboard.sh kiosk

# PIM638 ingest smoke test
curl -sS -X POST http://127.0.0.1:8080/api/enviro/ingest \
  -H 'Content-Type: application/json' \
  -d '{"nickname":"living-indoor","model":"indoor","uid":"test","timestamp":"2026-07-26T23:30:00Z","readings":{"temperature":22.1,"humidity":55.0,"pressure":997.0,"gas_resistance":36000,"aqi":12,"luminance":30,"color_temperature":4500,"voltage":4.0}}'
```

After code changes: restart `enviro-logger`; hard-refresh the browser when static asset versions change (dashboard currently uses `?v=8`).

Pi prerequisites:

```bash
sudo raspi-config nonint do_i2c 0
sudo raspi-config nonint do_spi 0
sudo reboot
```

The user must be in the `i2c`, `spi`, and `gpio` groups. `/dev/i2c-1` and
`/dev/spidev*` must exist after reboot; sensor initialization fails at startup
when I2C is unavailable. The firewall must allow TCP 8080 from PIM638 devices
on the LAN.

The supplied systemd unit is installation-specific: it runs as `dksis`, uses
`/home/dksis/Source/Pimoroni/enviro_logger`, and starts
`.venv/bin/enviro-logger`.

---

## 13. Change control

1. Update this spec first (or in the same change set).
2. Do not take silent product decisions — confirm ambiguous choices.
3. Keep venv-only dependency installs.
4. Preserve CSV column compatibility or document a versioned schema migration for BigQuery.
5. Keep Definitions page text in sync with `models.py` definition constants.
6. Keep PIM638 payload handling compatible with Pimoroni Enviro custom HTTP docs unless versioning an intentional break.

---

## 14. Revision history

| Date | Summary |
|------|---------|
| 2026-07-26 | Initial approved spec (v4) and core implementation. |
| 2026-07-26 | Monitor: fix Starlette `TemplateResponse` argument order (dashboard 500). |
| 2026-07-26 | Monitor: °C/°F temperature display toggle (`localStorage`). |
| 2026-07-26 | Monitor: per-metric charts + All/Accordion layout toggle (scale fix). |
| 2026-07-26 | Monitor: tooltips on KPIs, controls, and chart points. |
| 2026-07-26 | Monitor: Definitions page at `/definitions`. |
| 2026-07-26 | Add `POST /api/enviro/ingest` for PIM638 Enviro Indoor; separate indoor CSV; `web.host=0.0.0.0`; full SPEC refresh. |
| 2026-07-26 | Monitor: device dropdown to chart Enviro+ or PIM638 indoor data with same UI. |
| 2026-07-27 | Monitor: Daily and Weekly chart windows with UTC date-range pickers. |
| 2026-08-09 | Ingest: raw JSON parsing independent of content type; safe validation responses; clearer Indoor device labels and chart points. |
| 2026-09-16 | Reconciled runtime, API, dashboard, ingest, voltage, and Raspberry Pi prerequisites with implemented code. |
