import logging
import urllib.error
from datetime import timedelta

from celery import shared_task

from apps.notifications import telegram
from apps.notifications.models import Notification
from apps.notifications.services import dispatch_due
from common.time import now


@shared_task
def dispatch_due_reminders() -> int:
    return dispatch_due()


@shared_task(
    autoretry_for=(urllib.error.URLError, TimeoutError),
    retry_backoff=10,
    max_retries=3,
)
def send_telegram(notification_id: str) -> bool:
    n = Notification.objects.select_related("user__profile").filter(id=notification_id).first()
    if n is None or not telegram.enabled_for(n.user):
        return False
    try:
        telegram.send(n.user.profile.telegram_chat_id, telegram.render(n), telegram.keyboard(n))
    except telegram.TelegramError as e:
        logging.getLogger(__name__).warning("telegram delivery failed for %s: %s", n.id, e)
        return False
    return True


@shared_task
def send_daily_digests() -> int:
    from apps.notifications import bot

    return bot.send_digests()


@shared_task
def health_check() -> int:
    from apps.notifications import health

    return health.alert()


@shared_task
def purge_old_notifications() -> int:
    deleted, _ = Notification.objects.filter(created_at__lt=now() - timedelta(days=90)).delete()
    return deleted
