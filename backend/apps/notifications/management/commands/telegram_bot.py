"""Long-polls the Telegram bot (no public URL needed): /start and the done/missed buttons."""

import logging
import time
import urllib.error

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand

from apps.notifications import bot, telegram

log = logging.getLogger(__name__)
POLL_S = 50


class Command(BaseCommand):
    help = "Run the Telegram bot loop."

    def handle(self, *args, **options):
        if not settings.TELEGRAM_BOT_TOKEN:
            self.stdout.write("TELEGRAM_BOT_TOKEN is empty, bot is off.")
            while True:  # keep the container up quietly; set the token and restart it
                time.sleep(3600)
        offset = 0
        try:
            bot.setup_commands()
        except (telegram.TelegramError, urllib.error.URLError, TimeoutError) as e:
            log.warning("setMyCommands failed: %s", e)
        self.stdout.write("Telegram bot polling.")
        while True:
            try:
                updates = telegram.call(
                    "getUpdates",
                    {"offset": offset, "timeout": POLL_S, "allowed_updates": ["message", "callback_query"]},
                    timeout=POLL_S + 10,
                )
            except (telegram.TelegramError, urllib.error.URLError, TimeoutError) as e:
                log.warning("getUpdates failed: %s", e)
                time.sleep(5)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    bot.handle_update(update)
                except (telegram.TelegramError, urllib.error.URLError, TimeoutError, ValidationError) as e:
                    log.warning("update %s failed: %s", update.get("update_id"), e)
                except Exception:
                    # one bad update must not stop the bot: the offset already moved past it
                    log.exception("update %s crashed", update.get("update_id"))
