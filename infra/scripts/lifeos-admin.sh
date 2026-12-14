#!/usr/bin/env bash
# One click into the LifeOS admin, no password: asks the server over SSH for a 60-second,
# single-use sign-in link (manage.py admin_link) and opens it in its own window.
# Settings (mode 600): ~/.config/lifeos/admin.env with LIFEOS_HOST, LIFEOS_SSH_KEY, LIFEOS_ADMIN_EMAIL
# and optionally LIFEOS_URL.
set -euo pipefail

CONF="${XDG_CONFIG_HOME:-$HOME/.config}/lifeos/admin.env"
fail() {
  command -v notify-send >/dev/null 2>&1 && notify-send -i lifeos "LifeOS Admin" "$1"
  echo "lifeos-admin: $1" >&2
  exit 1
}

[[ -f "$CONF" ]] || fail "нет файла настроек $CONF"
# shellcheck source=/dev/null
. "$CONF"
URL="${LIFEOS_URL:-https://lifeos.tail098e69.ts.net}"
[[ -n "${LIFEOS_HOST:-}" && -n "${LIFEOS_SSH_KEY:-}" ]] || fail "в $CONF нужны LIFEOS_HOST и LIFEOS_SSH_KEY"
[[ "${LIFEOS_ADMIN_EMAIL:-}" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]] || fail "в $CONF нужен LIFEOS_ADMIN_EMAIL"

path="$(ssh -i "$LIFEOS_SSH_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 "$LIFEOS_HOST" \
  "cd ~/lifeos/backend && set -a && . ../.env && set +a && .venv/bin/python manage.py admin_link '$LIFEOS_ADMIN_EMAIL'" \
  2>/dev/null | tail -n 1)" || fail "сервер не выдал ссылку (Tailscale включён?)"
[[ "$path" == /*/link/* ]] || fail "неожиданный ответ сервера"

PROFILE="${XDG_DATA_HOME:-$HOME/.local/share}/lifeos/admin-browser"
for browser in google-chrome chromium; do
  if command -v "$browser" >/dev/null 2>&1; then
    exec "$browser" --app="$URL$path" --user-data-dir="$PROFILE" --class=LifeOSAdmin \
      --no-first-run --no-default-browser-check
  fi
done
exec xdg-open "$URL$path"
