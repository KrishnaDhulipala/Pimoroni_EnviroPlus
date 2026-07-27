# Enviro+ Logger (PIM458)

Python logger for a Pimoroni Enviro+ on Raspberry Pi 4+ (no PMS5003).

- Samples sensors once per minute
- Writes daily UTC CSV files
- Shows one metric at a time on the onboard LCD (proximity cycles pages + sparkline)
- Serves a 4:3 monitor dashboard (KPI cards + line charts, 60m / 24h toggle)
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
sudo raspi-config
# Interface Options -> enable I2C and SPI
sudo reboot
```

Add your user to hardware groups if needed:

```bash
sudo usermod -aG i2c,spi,gpio dksis
```

## 2. Create virtualenv (no system-level pip installs)

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

## 3. Configure

Edit `config/config.yaml` if needed. Defaults:

- `device_id`: `Rasp4Env+`
- `location`: `Living Room`
- sample every 60 seconds
- temperature compensation factor `2.25` (old-code standard)
- `web.host`: `0.0.0.0` (LAN-reachable for PIM638)
- ingest path: `/api/enviro/ingest`

## 4. Run manually

```bash
cd /home/dksis/Source/Pimoroni/enviro_logger
source .venv/bin/activate
enviro-logger
```

Monitor UI: [http://127.0.0.1:8080/](http://127.0.0.1:8080/)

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
sudo systemctl stop enviro-logger
sudo systemctl disable enviro-kiosk   # if installed
```

## 6. Chart CLI

```bash
source .venv/bin/activate
enviro-chart --interval minute --metric temperature_c
enviro-chart --interval hourly --plot line --metric all
enviro-chart --interval daily --plot box --metric humidity_pct
enviro-chart --interval weekly --plot box --metric all
```

PNGs are written under `charts/` unless `--output` is set.

Hourly / daily / weekly aggregations include **mean, median, Q1, Q3** (box plots use the raw minute values in each bucket).

## 7. Data & logs

| Kind | Path | Policy |
|------|------|--------|
| Enviro+ CSV | `data/csv/YYYY-MM-DD.csv` | one row / minute, UTC |
| PIM638 CSV | `data/csv/enviro_indoor/YYYY-MM-DD.csv` | HTTP ingest rows, UTC |
| App log | `logs/app/` | daily rotate, keep 60 |
| Error log | `logs/error/` | daily rotate, keep 60 |

Retention purge runs on startup and around UTC midnight daily.

## 8. PIM638 Enviro Indoor HTTP ingest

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

Manual test:

```bash
curl -sS -X POST http://127.0.0.1:8080/api/enviro/ingest \
  -H 'Content-Type: application/json' \
  -d @- <<'EOF'
{"nickname":"living-indoor","model":"indoor","uid":"test","timestamp":"2026-07-26T23:30:00Z","readings":{"temperature":22.1,"humidity":55.0,"pressure":997.0,"gas_resistance":36000,"aqi":12,"luminance":30,"color_temperature":4500,"voltage":4.0}}
EOF
```

## 9. BigQuery

Not implemented yet. `BigQueryUploader` is a stub hook called after each Enviro+ CSV write.

## LCD usage

Wave a hand near the light/proximity sensor to cycle:

temperature → pressure → humidity → light → oxidised → reduced → nh3
