"""Create or promote an administrator without the interactive createsuperuser prompt."""

from __future__ import annotations

import secrets
import string
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Category, CategoryScope, User, UserProfile, name_key
from apps.accounts.services import DEFAULT_CATEGORIES


def generate_password(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class Command(BaseCommand):
    help = "Create an administrator (or promote an existing user) and print the password."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("email")
        parser.add_argument("--password", default=None, help="Defaults to a generated password.")

    def handle(self, *args: Any, **options: Any) -> None:
        email = str(options["email"]).strip().lower()
        if "@" not in email:
            raise CommandError("A valid email is required.")
        user = User.objects.filter(email=email).first()
        password = options["password"]
        created = user is None
        if created:
            password = password or generate_password()
            user = User(email=email)
            user.set_password(password)
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.save()
        UserProfile.objects.get_or_create(user=user, defaults={"display_name": email.split("@")[0]})
        if created:
            # Same starting categories as registration, so the web app is usable immediately.
            Category.objects.bulk_create(
                Category(
                    user=user,
                    scope=CategoryScope.ANY,
                    name=name,
                    name_key=name_key(name),  # bulk_create bypasses Model.save()
                    system_key=key,
                    color=color,
                    sort_order=index,
                )
                for index, (key, name, color) in enumerate(DEFAULT_CATEGORIES)
            )
        self.stdout.write("Created" if created else "Promoted")
        if created or password:
            self.stdout.write(f"Password: {password or '(unchanged)'}")
