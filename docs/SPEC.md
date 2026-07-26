# Enviro+ Logger — Product & Technical Spec

**Project path:** `/home/dksis/Source/Pimoroni/enviro_logger`  
**Hardware:** Raspberry Pi 4+ with Pimoroni Enviro+ (PIM458)  
**Status:** Spec approved; core implementation delivered + monitor UI iterations  
**Language:** Python 3 (OOP)  
**Spec revision:** 2026-07-26 (post-delivery UI updates)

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

---

## 2. Confirmed decisions

| Topic | Decision |
|-------|----------|
| Config | YAML (`config/config.yaml`) |
| Sampling | One sensor sample per minute → one CSV row |
| Temperature (storage) | CPU compensation, factor `2.25` (old combined.py standard); CSV always °C |
| Temperature (display) | Monitor UI toggle °C / °F (display-only; preference in `localStorage`) |
| Timestamps | UTC, ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`) |
| `device_id` | `Rasp4Env+` |
| `location` | `Living Room` (omit/empty only if removed from config) |
| CSV layout | One file per day: `data/csv/YYYY-MM-DD.csv` |
| App/error logs | Daily rotate; keep 60 days; under `logs/app/` and `logs/error/` |
| Retention | On startup + daily (~UTC midnight) |
| BigQuery | **Deferred** — stub/extension point only |
| Chart CLI | matplotlib → PNG under `charts/` |
| Aggregations | Mean, median, quartiles (Q1/Q3); enough for box-and-whisker |
| Monitor charts | **One chart per metric** (independent Y scales) |
| Monitor layout | Toggle **All** (grid) vs **Accordion** (one expanded) |
| Monitor help | Hover tooltips + dedicated **Definitions** page |
| Runtime | systemd + README instructions |
| Environment | Project `.venv` only |

---

## 3. Sensors in scope

| Sensor | Metrics | Units |
|--------|---------|--------|
| BME280 | temperature (compensated), pressure, humidity | °C (stored), hPa, % |
| LTR559 | light, proximity | Lux; proximity for LCD page change |
| MICS6814 (gas) | oxidised, reduced, nh3 | kΩ |
| PMS5003 | — | **Out of scope** |

Light reading rule (legacy behaviour): if proximity ≥ 10, store lux as `1.0` for that sample.

Gas channels are **relative resistance trends**, not calibrated ppm concentrations (see Definitions page).

---

## 4. CSV schema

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

---

## 5. Displays

### 5.1 Onboard LCD (ST7735)

- Mode **B**: one metric per page.
- Proximity tap/wave cycles pages.
- Sparkline history on each page (legacy style).
- Metrics order: temperature → pressure → humidity → light → oxidised → reduced → nh3.
- LCD temperature display remains in °C (monitor °C/°F toggle does not change the LCD).

### 5.2 Default monitor (HDMI / primary display)

- Stack: local web UI (**FastAPI** + browser).
- Composition: **4:3** frame.
- Header: Enviro+ branding, `device_id`, `location`, UTC clock, °C/°F toggle, link to Definitions.
- **KPI cards** for latest values of all metrics.
- **Line charts:** one chart per metric with **independent Y-axis scales** (pressure must not flatten other series).
- **Layout toggle:**
  - **All** — grid of every metric chart.
  - **Accordion** — one metric expanded at a time; click headers to switch.
- **Time window toggle:** last **60 minutes** / last **24 hours**.
- **Temperature unit toggle:** °C / °F (display only; CSV/API stay `temperature_c`).
- **Tooltips:** hover/focus tips on KPIs, toggles, headers, and chart point tooltips (time + value + short description).
- **Definitions page:** `/definitions` — full glossary of chart metrics and dashboard controls; linked from the dashboard (and back).
- Refresh when a new minute sample arrives (UI polls; updates on sample version change).
- Layout and temperature unit preferences persist in browser `localStorage` when available.
- **Fullscreen kiosk on boot** (systemd + Chromium).
- **Manual open:** `scripts/open_dashboard.sh` (windowed) or `… kiosk`.

| URL | Purpose |
|-----|---------|
| `http://127.0.0.1:8080/` | Live dashboard |
| `http://127.0.0.1:8080/definitions` | Metric & control definitions |
| `http://127.0.0.1:8080/api/latest` | Latest sample JSON |
| `http://127.0.0.1:8080/api/history?window=60m\|24h` | History series JSON |
| `http://127.0.0.1:8080/api/health` | Health check |

Static UI assets use cache-busting query params when the dashboard HTML/JS/CSS change.

### 5.3 Definitions content (required)

Metric entries include: display name, short label, unit, sensor, CSV column, and full definition text.  
Control entries include: All / Accordion, 60 min / 24 hour, °C / °F, timestamp/UTC, `device_id` / `location`.

Source of truth in code: `METRIC_DEFINITIONS`, `METRIC_TIPS`, and `UI_DEFINITIONS` in `src/enviro_logger/models.py`.

---

## 6. Logging & retention

| Kind | Location | Policy |
|------|----------|--------|
| Sensor data | `data/csv/` | Daily CSV files |
| App log | `logs/app/` | Daily rotate, 60 backups |
| Error log | `logs/error/` | Daily rotate, 60 backups; ERROR+ only |

Retention deletes files under CSV and log dirs older than **60 days**, on process start and on a daily schedule.

CSV readers skip blank leading lines and rows without a `timestamp`.

---

## 7. Chart CLI

Entry: `enviro-chart`

- Intervals: `minute` | `hourly` | `daily` | `weekly`
- Plots: `line` (mean / median / IQR band) or `box` (box-and-whisker; not for minute)
- Metrics: any single metric or `all`
- Output: PNG under `charts/` unless `--output` is set

---

## 8. Architecture (implemented)

```
enviro_logger/
  config/config.yaml
  data/csv/
  logs/app/
  logs/error/
  charts/
  docs/SPEC.md             # this document
  scripts/                 # open_dashboard.sh, install_systemd.sh
  systemd/                 # enviro-logger.service, enviro-kiosk.service
  src/enviro_logger/
    app.py                 # EnviroApp orchestrator
    config.py
    models.py              # schema, tips, definitions
    datastore.py
    sensors/               # SensorSuite, TemperatureCompensator
    display/               # LcdDisplay
    logutil/               # CsvDataLogger, LoggingSetup, RetentionManager
    web/                   # FastAPI: dashboard + definitions + APIs
      templates/           # dashboard.html, definitions.html
      static/              # dashboard.css, dashboard.js
    charting/              # aggregator + CLI
    upload/                # BigQueryUploader stub
```

Console entry points:

- `enviro-logger` — main service (sample + LCD + web)
- `enviro-chart` — offline charts

---

## 9. Non-goals (current phase)

- PMS5003 / PM readings
- Live BigQuery upload (credentials, schema sync, upload marking)
- System-wide `pip` / apt Python package installs for app deps
- Cloud-hosted dashboard
- Changing stored temperature units away from Celsius

---

## 10. Future development backlog

Items below are **not** implemented unless marked otherwise. Confirm before building.

### 10.1 BigQuery upload (priority deferred item)

- [ ] Config block for project / dataset / table / credentials path
- [ ] Table schema matching CSV (+ optional upload metadata)
- [ ] Periodic uploader (interval TBD): read new CSV rows → insert
- [ ] Idempotency: mark uploaded rows/files; avoid duplicates
- [ ] Failure handling + error-log visibility
- [ ] Optional systemd timer vs in-process schedule
- [ ] Replace `BigQueryUploader` stub in `upload/bigquery.py`

### 10.2 Data quality & calibration

- [ ] Configurable compensation factor / disable compensation
- [ ] Sensor warm-up delay before first logged sample
- [ ] Out-of-range validation / NaN handling before CSV write
- [ ] Optional raw (uncompensated) temperature column

### 10.3 Dashboard enhancements

- [x] Per-metric charts with independent scales
- [x] All vs Accordion layout toggle
- [x] °C / °F display toggle
- [x] Tooltips on controls / KPIs / chart points
- [x] Definitions page (`/definitions`)
- [ ] Historical range picker beyond 60m / 24h
- [ ] Box-plot view on monitor UI (CLI already supports box)
- [ ] Alert thresholds / colour states on KPI cards
- [ ] Multi-device support (today: single `device_id`)
- [ ] Offline-capable assets (no CDN fonts/Chart.js dependency)
- [ ] Deep-link from KPI/chart header to the matching definitions anchor

### 10.4 Operations

- [ ] Healthcheck endpoint already present (`/api/health`) — extend with last-sample age
- [ ] Metrics export (Prometheus) optional
- [ ] Log rotation size caps in addition to daily
- [ ] Backup/export script for CSV before retention purge

### 10.5 Hardware options

- [ ] Optional PMS5003 support behind config flag (default off)
- [ ] LCD brightness / backlight schedule
- [ ] Proximity sensitivity tuning via config (partially present)
- [ ] Optional LCD °C/°F parity with monitor toggle

### 10.6 Packaging & UX

- [ ] Desktop `.desktop` launcher for manual dashboard
- [ ] First-run wizard for `device_id` / `location`
- [ ] Unit tests with mocked sensors (CI on non-Pi)

---

## 11. Runtime reference

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
source .venv/bin/activate
enviro-logger

# charts
enviro-chart --interval hourly --plot line --metric all

# systemd
sudo ./scripts/install_systemd.sh
sudo ./scripts/install_systemd.sh --with-kiosk

# manual UI
./scripts/open_dashboard.sh
./scripts/open_dashboard.sh kiosk
```

After UI code changes: restart `enviro-logger` (templates/app code) and hard-refresh the browser (static `?v=` assets).

Pi prerequisites: I2C and SPI enabled; user in `i2c`, `spi`, `gpio` groups.

---

## 12. Change control

When extending this system:

1. Update this spec first (or in the same change set).
2. Do not take silent product decisions — confirm ambiguous choices.
3. Keep venv-only dependency installs.
4. Preserve CSV column compatibility or document a versioned schema migration for BigQuery.
5. Keep Definitions page text in sync with `models.py` definition constants.

---

## 13. Revision history

| Date | Summary |
|------|---------|
| 2026-07-26 | Initial approved spec (v4) and core implementation. |
| 2026-07-26 | Monitor: fix Starlette `TemplateResponse` argument order (dashboard 500). |
| 2026-07-26 | Monitor: °C/°F temperature display toggle (`localStorage`). |
| 2026-07-26 | Monitor: per-metric charts + All/Accordion layout toggle (scale fix). |
| 2026-07-26 | Monitor: tooltips on KPIs, controls, and chart points. |
| 2026-07-26 | Monitor: Definitions page at `/definitions` with glossary of chart/control terms. |
