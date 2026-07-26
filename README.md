# Enviro+ Logger (PIM458)

Python logger for a Pimoroni Enviro+ on Raspberry Pi 4+ (no PMS5003).

- Samples sensors once per minute
- Writes daily UTC CSV files
- Shows one metric at a time on the onboard LCD (proximity cycles pages + sparkline)
- Serves a 4:3 monitor dashboard (KPI cards + line charts, 60m / 24h toggle)
- Chart CLI with mean / median / quartiles and box plots
- Daily rolling app/error logs and 60-day retention
- BigQuery upload deferred (stub only)

## Spec

Approved product/technical spec and future backlog: [`docs/SPEC.md`](docs/SPEC.md).

## Layout

```
enviro_logger/
  config/config.yaml
  data/csv/                 # YYYY-MM-DD.csv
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
| Sensor CSV | `data/csv/YYYY-MM-DD.csv` | one row / minute, UTC |
| App log | `logs/app/` | daily rotate, keep 60 |
| Error log | `logs/error/` | daily rotate, keep 60 |

Retention purge runs on startup and around UTC midnight daily.

## 8. BigQuery

Not implemented yet. `BigQueryUploader` is a stub hook called after each CSV write.

## LCD usage

Wave a hand near the light/proximity sensor to cycle:

temperature → pressure → humidity → light → oxidised → reduced → nh3
