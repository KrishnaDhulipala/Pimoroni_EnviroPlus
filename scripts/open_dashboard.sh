#!/usr/bin/env bash
# Open the Enviro+ monitor dashboard manually (windowed or kiosk).
set -euo pipefail

URL="http://127.0.0.1:8080/"
MODE="${1:-window}"

if [[ "$MODE" == "kiosk" ]]; then
  exec chromium-browser --kiosk --noerrdialogs --disable-infobars "$URL"
fi

if command -v xdg-open >/dev/null 2>&1; then
  exec xdg-open "$URL"
fi

if command -v chromium-browser >/dev/null 2>&1; then
  exec chromium-browser "$URL"
fi

echo "Open manually: $URL"
