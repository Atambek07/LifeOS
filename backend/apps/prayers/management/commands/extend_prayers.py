from django.core.management.base import BaseCommand

from apps.prayers.services import ensure_all


class Command(BaseCommand):
    help = "Fill the next two weeks of every enabled user's schedule with prayer events."

    def handle(self, *args, **options):
        self.stdout.write(f"days filled: {ensure_all()}")
