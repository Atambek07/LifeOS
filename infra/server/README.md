# LifeOS on a small server

Runs the API, the Celery worker with beat, the Telegram bot and a daily database dump on a
1 GB Ubuntu 22.04 box, without Docker. The site is private: `tailscale serve` publishes it
over HTTPS inside your tailnet only.

## First time

1. Copy the code: `rsync -az backend infra ubuntu@SERVER:/home/ubuntu/lifeos/`
2. On the server: `sudo bash ~/lifeos/infra/server/setup.sh`
3. Put the bot token and the OpenRouter key into `~/lifeos/.env` (mode 600):
   `TELEGRAM_BOT_TOKEN=…`, `OPENROUTER_API_KEY=…`
4. Load data if you have it: `psql "$DATABASE_URL" < dump.sql`
5. From the laptop: `LIFEOS_HOST=ubuntu@SERVER LIFEOS_SSH_KEY=key infra/server/deploy.sh`
6. Private HTTPS:
   ```bash
   sudo tailscale up --hostname=lifeos            # open the printed login link
   sudo tailscale serve --bg http://127.0.0.1:8090
   ```
   Then add the name to `~/lifeos/.env` and restart the API:
   `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,lifeos.<tailnet>.ts.net`,
   `CSRF_TRUSTED_ORIGINS=https://lifeos.<tailnet>.ts.net`, `sudo systemctl restart lifeos-web`

Only one copy of the bot may run: stop the laptop's `telegram`, `worker` and `beat`
containers (or leave `TELEGRAM_BOT_TOKEN` empty there).

## Every update

`LIFEOS_HOST=ubuntu@SERVER LIFEOS_SSH_KEY=key infra/server/deploy.sh`

## Checks

- In Telegram: `/status`
- `systemctl status lifeos-web lifeos-worker lifeos-bot`, `journalctl -u lifeos-worker -f`
- Dumps: `~/lifeos/backups/` (not pruned automatically)
