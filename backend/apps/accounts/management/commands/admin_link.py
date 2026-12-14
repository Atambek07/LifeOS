"""Print a 60-second, single-use admin sign-in link (path only) for an active staff user."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.admin_link import admin_link_path
from apps.accounts.models import User


class Command(BaseCommand):
    help = "Print a one-time admin sign-in path for an active staff user (valid 60 seconds)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("email")

    def handle(self, *args: Any, **options: Any) -> None:
        email = str(options["email"]).strip().lower()
        user = User.objects.filter(email=email, is_active=True, is_staff=True).first()
        if user is None:
            raise CommandError(f"No active admin with email {email}.")
        self.stdout.write(admin_link_path(user))
