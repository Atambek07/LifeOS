from celery import shared_task

from apps.life.services import extend_all_preparation


@shared_task
def plan_preparation_all() -> int:
    return extend_all_preparation()
