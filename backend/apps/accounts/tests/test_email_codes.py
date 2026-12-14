import re
from datetime import timedelta

import pytest
import time_machine
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import User
from conftest import PASSWORD

COOKIE = settings.REFRESH_COOKIE["name"]
EMAIL = "friend@example.com"
NEW_PASSWORD = "An0ther-Str0ng-Pass"


@pytest.fixture(autouse=True)
def clear_codes():
    cache.clear()
    yield
    cache.clear()


def last_code(mailoutbox) -> str:
    return re.search(r"\b(\d{6})\b", mailoutbox[-1].body).group(1)


def other(code: str) -> str:
    return "000000" if code != "000000" else "111111"


def signup(client, **overrides):
    payload = {
        "email": EMAIL,
        "password": PASSWORD,
        "display_name": "Друг",
        "timezone": "Asia/Bishkek",
        "language": "ru",
    }
    return client.post("/api/v1/auth/register/", {**payload, **overrides}, format="json")


def verify(client, code, email=EMAIL):
    return client.post("/api/v1/auth/email/verify/", {"email": email, "code": code}, format="json")


def resend(client, email=EMAIL):
    return client.post("/api/v1/auth/email/resend/", {"email": email}, format="json")


def later(seconds: int):
    return time_machine.travel(timezone.now() + timedelta(seconds=seconds))


@pytest.mark.django_db
class TestEmailVerification:
    def test_correct_code_activates_and_signs_in(self, anon_client, mailoutbox):
        signup(anon_client)
        assert "10" in mailoutbox[0].body  # tells how long the code lives
        res = verify(anon_client, last_code(mailoutbox))

        assert res.status_code == 200
        assert res.json()["access"]
        assert res.json()["profile"]["email"] == EMAIL
        assert res.cookies[COOKIE]["httponly"]
        user = User.objects.get(email=EMAIL)
        assert user.is_active and user.email_verified_at is not None
        assert user.check_password(PASSWORD)

    def test_code_works_once(self, anon_client, mailoutbox):
        signup(anon_client)
        code = last_code(mailoutbox)
        assert verify(anon_client, code).status_code == 200
        assert verify(APIClient(), code).status_code == 400

    def test_wrong_code(self, anon_client, mailoutbox):
        signup(anon_client)
        res = verify(anon_client, other(last_code(mailoutbox)))
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "CODE_INVALID"
        assert User.objects.get(email=EMAIL).is_active is False

    def test_five_wrong_attempts_burn_the_code(self, anon_client, mailoutbox):
        signup(anon_client)
        code = last_code(mailoutbox)
        for _ in range(5):
            verify(anon_client, other(code))
        res = verify(anon_client, code)
        assert res.status_code == 400
        assert res.json()["error"]["code"] in {"CODE_TOO_MANY_ATTEMPTS", "CODE_EXPIRED"}

    def test_code_expires_after_ten_minutes(self, anon_client, mailoutbox):
        signup(anon_client)
        code = last_code(mailoutbox)
        with later(11 * 60):
            assert verify(anon_client, code).status_code == 400

    def test_resend_waits_a_minute_then_sends_a_new_code(self, anon_client, mailoutbox):
        signup(anon_client)
        first = last_code(mailoutbox)
        res = resend(anon_client)
        assert res.status_code == 429
        assert res.json()["error"]["code"] == "CODE_TOO_SOON"

        with later(61):
            assert resend(anon_client).status_code == 204
            assert len(mailoutbox) == 2
            assert verify(APIClient(), first).status_code == 400
            assert verify(anon_client, last_code(mailoutbox)).status_code == 200

    def test_resend_for_unknown_email_reveals_nothing(self, anon_client, mailoutbox):
        assert resend(anon_client, "nobody@example.com").status_code == 204
        assert mailoutbox == []

    def test_signing_up_again_before_verifying_replaces_the_password(self, anon_client, mailoutbox):
        signup(anon_client)
        with later(61):
            assert signup(APIClient(), password=NEW_PASSWORD).status_code == 202
            assert verify(anon_client, last_code(mailoutbox)).status_code == 200
        user = User.objects.get(email=EMAIL)
        assert user.check_password(NEW_PASSWORD)
        assert User.objects.filter(email=EMAIL).count() == 1

    def test_login_before_verifying_asks_for_the_code(self, anon_client, mailoutbox):
        signup(anon_client)
        with later(61):
            res = anon_client.post("/api/v1/auth/login/", {"email": EMAIL, "password": PASSWORD})
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"
        assert len(mailoutbox) == 2  # a fresh code was sent

    def test_login_with_wrong_password_on_pending_account_stays_generic(self, anon_client, mailoutbox):
        signup(anon_client)
        res = anon_client.post("/api/v1/auth/login/", {"email": EMAIL, "password": "wrong-password"})
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "INVALID_CREDENTIALS"

    def test_blocked_user_gets_no_code(self, anon_client, user, mailoutbox):
        user.is_active = False
        user.email_verified_at = timezone.now()  # verified once, then blocked by an admin
        user.save()
        assert resend(anon_client, user.email).status_code == 204
        assert mailoutbox == []

    def test_mail_failure_does_not_leave_an_account(self, anon_client, monkeypatch):
        def broken(*args, **kwargs):
            raise OSError("smtp down")

        monkeypatch.setattr("apps.accounts.email_codes.send_mail", broken)
        res = signup(anon_client)
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "EMAIL_UNAVAILABLE"
        assert not User.objects.filter(email=EMAIL).exists()


@pytest.mark.django_db
class TestPasswordReset:
    def request(self, client, email):
        return client.post("/api/v1/auth/password/reset/", {"email": email}, format="json")

    def confirm(self, client, email, code, password=NEW_PASSWORD):
        body = {"email": email, "code": code, "new_password": password}
        return client.post("/api/v1/auth/password/reset/confirm/", body, format="json")

    def test_reset_with_code_sets_new_password_and_signs_in(self, anon_client, user, mailoutbox):
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

        from apps.accounts.auth import issue_tokens

        issue_tokens(user)  # an old session elsewhere
        assert self.request(anon_client, user.email.upper()).status_code == 204
        res = self.confirm(anon_client, user.email, last_code(mailoutbox))

        assert res.status_code == 200
        assert res.json()["access"]
        user.refresh_from_db()
        assert user.check_password(NEW_PASSWORD)
        old = OutstandingToken.objects.filter(user=user).order_by("created_at").first()
        assert hasattr(old, "blacklistedtoken")

    def test_unknown_email_reveals_nothing(self, anon_client, mailoutbox):
        assert self.request(anon_client, "nobody@example.com").status_code == 204
        assert mailoutbox == []

    def test_weak_new_password_keeps_the_code(self, anon_client, user, mailoutbox):
        self.request(anon_client, user.email)
        code = last_code(mailoutbox)
        res = self.confirm(anon_client, user.email, code, password="12345")
        assert res.status_code == 400
        assert "new_password" in res.json()["error"]["details"]
        assert self.confirm(anon_client, user.email, code).status_code == 200

    def test_wrong_code(self, anon_client, user, mailoutbox):
        self.request(anon_client, user.email)
        res = self.confirm(anon_client, user.email, other(last_code(mailoutbox)))
        assert res.status_code == 400
        user.refresh_from_db()
        assert user.check_password(PASSWORD)

    def test_verify_code_cannot_reset_a_password(self, anon_client, mailoutbox):
        signup(anon_client)
        assert self.confirm(anon_client, EMAIL, last_code(mailoutbox)).status_code == 400


@pytest.mark.django_db
def test_google_takes_over_an_unverified_signup_without_its_password(anon_client, monkeypatch, settings):
    """Anyone may sign up with someone else's email; Google proves who really owns it."""
    settings.GOOGLE_CLIENT_ID = "cid"
    signup(anon_client)
    claims = {"aud": "cid", "iss": "accounts.google.com", "email": EMAIL, "email_verified": "true"}
    monkeypatch.setattr(services, "google_claims", lambda credential: claims)

    res = anon_client.post("/api/v1/auth/google/", {"credential": "t"}, format="json")
    assert res.status_code == 200
    user = User.objects.get(email=EMAIL)
    assert user.is_active and user.email_verified_at is not None
    assert not user.has_usable_password()
