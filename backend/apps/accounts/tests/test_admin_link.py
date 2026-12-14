from datetime import timedelta
from io import StringIO

import pytest
import time_machine
from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import Client
from django.utils import timezone

ADMIN = "/" + settings.ADMIN_URL


@pytest.fixture
def staff(make_user):
    user = make_user("boss@example.com")
    user.is_staff = user.is_superuser = True
    user.save()
    return user


def mint(email: str) -> str:
    out = StringIO()
    call_command("admin_link", email, stdout=out)
    return out.getvalue().strip()


def signed_in(client: Client) -> bool:
    return client.get(ADMIN).status_code == 200


def follow(path: str) -> Client:
    client = Client()
    client.get(path)
    return client


@pytest.mark.django_db
class TestAdminLink:
    def test_link_signs_the_admin_in_without_a_password(self, staff):
        path = mint(staff.email)
        assert path.startswith(ADMIN + "link/")

        client = Client()
        res = client.get(path)
        assert res.status_code == 302
        assert res["Location"] == ADMIN
        assert signed_in(client)

    def test_link_works_only_once(self, staff):
        path = mint(staff.email)
        assert signed_in(follow(path))
        assert not signed_in(follow(path))

    def test_link_expires_after_a_minute(self, staff):
        path = mint(staff.email)
        with time_machine.travel(timezone.now() + timedelta(seconds=61)):
            assert not signed_in(follow(path))

    def test_tampered_link_is_rejected(self, staff):
        path = mint(staff.email)
        assert not signed_in(follow(path[:-4] + "abc/"))

    def test_only_active_staff_get_a_link(self, staff, user):
        with pytest.raises(CommandError):
            mint(user.email)
        staff.is_active = False
        staff.save()
        with pytest.raises(CommandError):
            mint(staff.email)

    def test_blocked_after_minting_cannot_use_the_link(self, staff):
        path = mint(staff.email)
        staff.is_active = False
        staff.save()
        assert not signed_in(follow(path))
