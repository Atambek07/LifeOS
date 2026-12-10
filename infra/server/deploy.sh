#!/usr/bin/env bash
# Ship the current checkout to the server and restart LifeOS. Run from lifeos-main/ on the laptop:
#   LIFEOS_HOST=ubuntu@server LIFEOS_SSH_KEY=path/to/key infra/server/deploy.sh
set -euo pipefail

HOST="${LIFEOS_HOST:?set LIFEOS_HOST, e.g. ubuntu@your-server}"
KEY="${LIFEOS_SSH_KEY:?set LIFEOS_SSH_KEY to the server ssh key}"
SSH="ssh -i $KEY -o IdentitiesOnly=yes"
DIR=/home/ubuntu/lifeos

echo "== build the web app (in the dev frontend container)"
docker compose -f infra/compose/docker-compose.yml exec -T frontend npm run -s build

echo "== copy code"
rsync -az -e "$SSH" \
  --exclude .venv --exclude __pycache__ --exclude staticfiles --exclude celerybeat-schedule \
  backend infra "$HOST:$DIR/"
rsync -az -e "$SSH" frontend/dist "$HOST:$DIR/frontend/"

echo "== install, migrate, restart"
$SSH "$HOST" "set -e; cd $DIR/backend
  ~/.local/bin/uv venv -q --python 3.12 .venv 2>/dev/null || true
  ~/.local/bin/uv pip install -q --python .venv/bin/python -r requirements/base.txt
  set -a; . $DIR/.env; set +a
  .venv/bin/python manage.py migrate --noinput
  .venv/bin/python manage.py collectstatic --noinput -v 0
  sudo systemctl enable -q lifeos-web lifeos-worker lifeos-bot lifeos-backup.timer
  sudo systemctl restart lifeos-web lifeos-worker lifeos-bot
  sudo systemctl start lifeos-backup.timer
  systemctl is-active lifeos-web lifeos-worker lifeos-bot"
echo "deployed"
