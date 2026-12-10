#!/usr/bin/env bash
# One-time setup of a small Ubuntu 22.04 server (1 GB RAM) for LifeOS without Docker.
# Run on the server: sudo bash ~/lifeos/infra/server/setup.sh
# Safe to run again: every step checks what is already there.
set -euo pipefail

APP_USER="${APP_USER:-ubuntu}"
APP_DIR="/home/$APP_USER/lifeos"
ENV_FILE="$APP_DIR/.env"

echo "== swap 2G (keeps 1 GB of RAM from running out)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
sysctl -qw vm.swappiness=10
grep -q '^vm.swappiness' /etc/sysctl.conf || echo 'vm.swappiness=10' >> /etc/sysctl.conf

echo "== packages"
DEBIAN_FRONTEND=noninteractive apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq postgresql redis-server nginx python3-pip rsync >/dev/null

echo "== redis 7+ from redis.io: Ubuntu 22.04 ships 6.0, too old for Celery's ZRANGE BYSCORE"
if ! redis-server --version | grep -qE 'v=([7-9]|[1-9][0-9])\.'; then
  curl -fsSL https://packages.redis.io/gpg | gpg --dearmor --yes -o /usr/share/keyrings/redis-archive-keyring.gpg
  echo "deb [signed-by=/usr/share/keyrings/redis-archive-keyring.gpg] https://packages.redis.io/deb $(lsb_release -cs) main" \
    > /etc/apt/sources.list.d/redis.list
  DEBIAN_FRONTEND=noninteractive apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq -o Dpkg::Options::=--force-confold redis-server redis-tools >/dev/null
fi
# the newer unit is Type=notify: redis must be supervised by systemd, not daemonize itself
sed -i 's/^daemonize yes/daemonize no/; s/^supervised no/supervised systemd/' /etc/redis/redis.conf
grep -q '^maxmemory 64mb' /etc/redis/redis.conf || echo 'maxmemory 64mb' >> /etc/redis/redis.conf
systemctl restart redis-server

echo "== postgres: tuned for a tiny box"
sudo -u postgres psql -qc "ALTER SYSTEM SET shared_buffers = '64MB'"
sudo -u postgres psql -qc "ALTER SYSTEM SET max_connections = '20'"
sudo -u postgres psql -qc "ALTER SYSTEM SET work_mem = '4MB'"
systemctl restart postgresql

mkdir -p "$APP_DIR/backups"
chmod 711 "/home/$APP_USER"  # nginx (www-data) may pass through to the web build, not list it
chown -R "$APP_USER:$APP_USER" "$APP_DIR"

if [ ! -f "$ENV_FILE" ]; then
  echo "== secrets (generated here, they never leave the server)"
  DB_PASS="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
  sudo -u postgres psql -qc "CREATE ROLE lifeos LOGIN PASSWORD '$DB_PASS'"
  sudo -u postgres psql -qc "CREATE DATABASE lifeos OWNER lifeos"
  umask 077
  cat > "$ENV_FILE" <<EOF
DJANGO_SETTINGS_MODULE=config.settings.production
DJANGO_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=postgres://lifeos:$DB_PASS@127.0.0.1:5432/lifeos
REDIS_URL=redis://127.0.0.1:6379/0
CELERY_BROKER_URL=redis://127.0.0.1:6379/1
BACKUP_DIR=$APP_DIR/backups
AI_ENABLED=false
EOF
  chown "$APP_USER:$APP_USER" "$ENV_FILE"
fi

echo "== uv and Python 3.12 for the app user"
sudo -u "$APP_USER" -H bash -c 'test -x ~/.local/bin/uv || python3 -m pip install --user -q uv; ~/.local/bin/uv python install 3.12 >/dev/null'

echo "== services and nginx site (port 8090, published by tailscale serve)"
install -m 644 "$APP_DIR"/infra/server/lifeos-*.service "$APP_DIR"/infra/server/lifeos-*.timer /etc/systemd/system/
install -m 644 "$APP_DIR/infra/server/nginx.conf" /etc/nginx/sites-available/lifeos
ln -sf /etc/nginx/sites-available/lifeos /etc/nginx/sites-enabled/lifeos
nginx -t -q && systemctl reload nginx
systemctl daemon-reload
echo "setup done; next: infra/server/deploy.sh from the laptop"
