#!/usr/bin/env bash
# Open LifeOS in its own window (Chrome/Chromium app mode), starting the stack first.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
URL="http://localhost:27340/"
PROFILE="${XDG_DATA_HOME:-$HOME/.local/share}/lifeos/browser"

"$ROOT/infra/scripts/lifeos-start-stack.sh" || true

# Wait for Vite to answer (first run installs node_modules inside the container).
for _ in $(seq 1 180); do
  if curl -fsS -o /dev/null "$URL"; then
    break
  fi
  sleep 2
done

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
