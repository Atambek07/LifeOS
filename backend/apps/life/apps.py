from django.apps import AppConfig


class LifeConfig(AppConfig):
    name = "apps.life"
    label = "life"
    verbose_name = "Life"

    def ready(self) -> None:
        from apps.life import telegram  # noqa: F401  (registers the bot extensions)
