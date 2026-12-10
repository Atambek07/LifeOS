from celery import shared_task

from apps.prayers.services import ensure_all


@shared_task
def extend_prayers() -> int:
    return ensure_all()
