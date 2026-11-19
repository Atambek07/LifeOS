#!/usr/bin/env bash
# Bring the LifeOS Docker stack up in the background. Safe to run on every login.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE=(docker compose)
if [ -f "$ROOT/.env" ]; then COMPOSE+=(--env-file "$ROOT/.env"); fi
COMPOSE+=(-f "$ROOT/infra/compose/docker-compose.yml")
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/lifeos"
mkdir -p "$STATE_DIR"
LOG="$STATE_DIR/stack.log"

exec >>"$LOG" 2>&1
echo "[$(date -Is)] LifeOS: starting stack"

# Right after a login the Docker daemon may still be starting.
for _ in $(seq 1 60); do
  docker info >/dev/null 2>&1 && break
  sleep 2
done
if ! docker info >/dev/null 2>&1; then
  echo "[$(date -Is)] LifeOS: docker daemon is not available"
  exit 1
fi

cd "$ROOT"
"${COMPOSE[@]}" up -d --remove-orphans
echo "[$(date -Is)] LifeOS: stack is up"
