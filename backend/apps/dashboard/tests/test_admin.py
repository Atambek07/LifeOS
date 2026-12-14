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


@pytest.mark.django_db
class TestDashboard:
    def test_reports_people_usage_and_health(self, admin_client, user, make_user):
        from apps.life.services import expense_add
        from apps.tasks.services import task_create

        task_create(user=user, title="Купить хлеб")
        task_create(user=user, title="Позвонить")
        expense_add(user, "150", "кофе")
        idle = make_user("idle@example.com")

        res = admin_client.get(ADMIN)
        assert res.status_code == 200
        ctx = res.context

        kpis = {k["key"]: k["value"] for k in ctx["kpis"]}
        assert kpis["users"] == 3  # user, idle, boss
        assert kpis["active_7d"] == 1

        people = {row["email"]: row for row in ctx["people"]}
        assert people[user.email]["actions_7d"] == 3
        assert people[user.email]["top"] == "Задачи"
        assert people[user.email]["last_activity"] is not None
        assert people[idle.email]["actions_7d"] == 0
        assert ctx["people"][0]["email"] == user.email  # most recently active first

        usage = {row["label"]: row for row in ctx["usage"]}
        assert usage["Задачи"]["week"] == 2
        assert usage["Траты"]["users_week"] == 1

        assert {h["name"] for h in ctx["health"]} >= {"База данных", "Redis", "Celery"}
        assert '"datasets"' in ctx["activity_chart"]
        html = res.content.decode()
        assert user.email in html and "Состояние системы" in html

    def test_health_reports_broken_services_instead_of_crashing(self, admin_client, monkeypatch):
        from apps.dashboard import admin_dashboard

        def boom(*args, **kwargs):
            raise ConnectionError("down")

        monkeypatch.setattr(admin_dashboard, "_redis_ping", boom)
        monkeypatch.setattr(admin_dashboard, "_celery_ping", boom)

        res = admin_client.get(ADMIN)
        assert res.status_code == 200
        health = {h["name"]: h for h in res.context["health"]}
        assert health["Redis"]["ok"] is False
        assert health["Celery"]["ok"] is False
        assert health["База данных"]["ok"] is True
