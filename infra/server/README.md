# LifeOS on a small server

Runs the API, the Celery worker with beat, the Telegram bot and a daily database dump on a
1 GB Ubuntu 22.04 box, without Docker. `tailscale funnel` publishes the site over HTTPS on the
internet (`tailscale serve` instead keeps it inside your tailnet).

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

7. Public access and sign-in (optional):
   ```bash
   sudo tailscale funnel --bg http://127.0.0.1:8090   # off: sudo tailscale funnel --https=443 off
   ```
   In `~/lifeos/.env`: `GOOGLE_CLIENT_ID=…apps.googleusercontent.com` (Google Cloud → Google Auth
   Platform → Clients → Web application, origin `https://lifeos.<tailnet>.ts.net`; the consent
   screen needs `https://lifeos.<tailnet>.ts.net/privacy.html`), `JWT_REFRESH_DAYS=90`,
   `REGISTRATION_OPEN=false` (Google sign-in still creates accounts). Restart `lifeos-web`.
8. Email codes (sign-up confirmation, password reset). Gmail: create an app password at
   https://myaccount.google.com/apppasswords, then in `~/lifeos/.env`:
   `EMAIL_HOST=smtp.gmail.com`, `EMAIL_HOST_USER=you@gmail.com`, `EMAIL_HOST_PASSWORD=<app password>`,
   `DEFAULT_FROM_EMAIL=LifeOS <you@gmail.com>`, and `REGISTRATION_OPEN=true` once a test email arrives.
   Restart `lifeos-web`.

## Every update

`LIFEOS_HOST=ubuntu@SERVER LIFEOS_SSH_KEY=key infra/server/deploy.sh`

## Checks

- In Telegram: `/status`
- `systemctl status lifeos-web lifeos-worker lifeos-bot`, `journalctl -u lifeos-worker -f`
- Dumps: `~/lifeos/backups/` (not pruned automatically)
