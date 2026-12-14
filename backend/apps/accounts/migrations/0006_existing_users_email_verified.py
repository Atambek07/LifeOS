"""Every account that exists before email codes was trusted (Google, admin, old sign-up).

Mark them verified so that "inactive and unverified" means only a sign-up still waiting for
its code, never an account an admin has blocked.
"""

from django.db import migrations
from django.db.models import F


def mark_verified(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(email_verified_at__isnull=True).update(email_verified_at=F("date_joined"))


class Migration(migrations.Migration):
    dependencies = [("accounts", "0005_profile_telegram_digests")]

    operations = [migrations.RunPython(mark_verified, migrations.RunPython.noop)]
