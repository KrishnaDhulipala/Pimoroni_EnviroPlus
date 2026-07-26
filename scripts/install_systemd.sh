#!/usr/bin/env bash
# Install systemd units for logger + optional kiosk.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UNIT_DIR=/etc/systemd/system

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run with sudo: sudo $0 [--with-kiosk]"
  exit 1
fi

install -m 644 "$ROOT/systemd/enviro-logger.service" "$UNIT_DIR/enviro-logger.service"
systemctl daemon-reload
systemctl enable enviro-logger.service
systemctl restart enviro-logger.service
echo "Installed and started enviro-logger.service"

if [[ "${1:-}" == "--with-kiosk" ]]; then
  install -m 644 "$ROOT/systemd/enviro-kiosk.service" "$UNIT_DIR/enviro-kiosk.service"
  systemctl daemon-reload
  systemctl enable enviro-kiosk.service
  systemctl restart enviro-kiosk.service
  echo "Installed and started enviro-kiosk.service"
fi

systemctl --no-pager --full status enviro-logger.service || true
