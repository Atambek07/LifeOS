#!/usr/bin/env bash
# Open LifeOS in its own window (Chrome/Chromium app mode).
# Phone and laptop share the server's database, so the window opens the server, not the
# local dev stack. LIFEOS_URL=http://localhost:27340/ opens the dev stack instead.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
URL="${LIFEOS_URL:-https://lifeos.tail098e69.ts.net/}"
PROFILE="${XDG_DATA_HOME:-$HOME/.local/share}/lifeos/browser"

if [[ "$URL" == http://localhost* ]]; then
  "$ROOT/infra/scripts/lifeos-start-stack.sh" || true
  # Wait for Vite to answer (first run installs node_modules inside the container).
  for _ in $(seq 1 180); do
    if curl -fsS -o /dev/null "$URL"; then
      break
    fi
    sleep 2
  done
fi

cd "$ROOT"

if command -v google-chrome >/dev/null 2>&1; then
  exec google-chrome \
    --app="$URL" \
    --user-data-dir="$PROFILE" \
    --class=LifeOS \
    --no-first-run \
    --no-default-browser-check
elif command -v chromium >/dev/null 2>&1; then
  exec chromium \
    --app="$URL" \
    --user-data-dir="$PROFILE" \
    --class=LifeOS \
    --no-first-run \
    --no-default-browser-check
else
  exec xdg-open "$URL"
fi
