import pytest
from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.test import Client
from django.urls import reverse

ADMIN = "/" + settings.ADMIN_URL


@pytest.fixture
def admin_client(make_user):
    staff = make_user("boss@example.com")
    staff.is_staff = staff.is_superuser = True
    staff.save()
    client = Client()
    client.force_login(staff)
    return client


def lifeos_models():
    return [m for m in apps.get_models() if m.__module__.startswith(("apps.", "common."))]


@pytest.mark.django_db
class TestAdminPages:
    def test_every_lifeos_model_is_managed_in_admin(self):
        missing = [m._meta.label for m in lifeos_models() if not admin.site.is_registered(m)]
        assert missing == []

    def test_every_changelist_and_add_page_opens(self, admin_client):
        for model in admin.site._registry:
            info = f"{model._meta.app_label}_{model._meta.model_name}"
            res = admin_client.get(reverse(f"admin:{info}_changelist"))
            assert res.status_code == 200, info
            if admin.site._registry[model].has_add_permission(res.wsgi_request):
                assert admin_client.get(reverse(f"admin:{info}_add")).status_code == 200, info

    def test_user_change_page_opens(self, admin_client, user):
        assert admin_client.get(reverse("admin:accounts_user_change", args=[user.pk])).status_code == 200

    def test_admin_uses_unfold_theme(self, admin_client):
        res = admin_client.get(ADMIN)
        assert res.status_code == 200
        assert b"unfold" in res.content

    def test_regular_user_is_sent_to_login(self, user):
        client = Client()
        client.force_login(user)
        res = client.get(ADMIN)
        assert res.status_code == 302
        assert "login" in res["Location"]
