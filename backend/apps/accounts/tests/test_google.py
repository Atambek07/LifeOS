import pytest
from django.test import override_settings

from apps.accounts import services
from apps.accounts.models import Category, User
from common.models import AuditLog
from conftest import PASSWORD

CLIENT_ID = "test-client.apps.googleusercontent.com"
URL = "/api/v1/auth/google/"


def claims(**overrides):
    data = {
        "aud": CLIENT_ID,
        "iss": "https://accounts.google.com",
        "email": "Friend@Gmail.com",
        "email_verified": "true",
        "name": "Друг",
    }
    data.update(overrides)
    return data


class FakeGoogle:
    def __init__(self):
        self.claims = claims()
        self.tokens = []

    def __call__(self, credential):
        self.tokens.append(credential)
        return self.claims


@pytest.fixture
def google(monkeypatch):
    """Replace the network call to Google with fixed claims; tests set `google.claims`."""
    fake = FakeGoogle()
    monkeypatch.setattr(services, "google_claims", fake)
    return fake


def sign_in(client, **body):
    return client.post(URL, {"credential": "id-token", "timezone": "Asia/Bishkek", **body}, format="json")


@pytest.mark.django_db
class TestGoogleSignIn:
    @pytest.fixture(autouse=True)
    def configured(self, settings):
        settings.GOOGLE_CLIENT_ID = CLIENT_ID

    def test_creates_account_even_when_registration_closed(self, anon_client, google, settings):
        settings.REGISTRATION_OPEN = False
        res = sign_in(anon_client)
        assert res.status_code == 200
        body = res.json()
        assert body["access"]
        assert body["profile"]["email"] == "friend@gmail.com"
        assert body["profile"]["display_name"] == "Друг"
        assert body["profile"]["timezone"] == "Asia/Bishkek"
        assert res.cookies[settings.REFRESH_COOKIE["name"]].value
        assert google.tokens == ["id-token"]

        user = User.objects.get(email="friend@gmail.com")
        assert not user.has_usable_password()
        assert Category.objects.filter(user=user, system_key="rest").exists()
        assert AuditLog.objects.filter(user=user, action="LOGIN").exists()

    def test_existing_account_signs_in_without_duplicate(self, anon_client, google, user):
        google.claims = claims(email=user.email.upper())
        res = sign_in(anon_client)
        assert res.status_code == 200
        assert res.json()["profile"]["email"] == user.email
        assert User.objects.filter(email=user.email).count() == 1
        user.refresh_from_db()
        assert user.check_password(PASSWORD)  # the owner's password login keeps working

    @pytest.mark.parametrize(
        "bad",
        [
            {"aud": "someone-else.apps.googleusercontent.com"},
            {"iss": "https://evil.example.com"},
            {"email_verified": "false"},
            {"email": ""},
        ],
    )
    def test_rejects_untrusted_tokens(self, anon_client, google, bad):
        google.claims = claims(**bad)
        res = sign_in(anon_client)
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "GOOGLE_TOKEN_INVALID"
        assert not User.objects.filter(email="friend@gmail.com").exists()

    def test_inactive_user_rejected(self, anon_client, google, user):
        user.is_active = False
        user.save()
        google.claims = claims(email=user.email)
        assert sign_in(anon_client).status_code == 401

    def test_get_returns_public_client_id(self, anon_client):
        res = anon_client.get(URL)
        assert res.status_code == 200
        assert res.json() == {"client_id": CLIENT_ID}


@pytest.mark.django_db
@override_settings(GOOGLE_CLIENT_ID="")
def test_disabled_without_client_id(anon_client, google):
    assert anon_client.get(URL).json() == {"client_id": ""}
    res = sign_in(anon_client)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "GOOGLE_DISABLED"
    assert google.tokens == []
