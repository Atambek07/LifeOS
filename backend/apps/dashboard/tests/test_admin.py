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


def run_action(client, action, users, **extra):
    url = reverse("admin:accounts_user_changelist")
    return client.post(url, {"action": action, "_selected_action": [u.pk for u in users], **extra})


@pytest.mark.django_db
class TestUserManagement:
    def test_block_revokes_sessions_and_is_audited(self, admin_client, user):
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

        from apps.accounts.auth import issue_tokens
        from common.models import AuditLog

        issue_tokens(user)
        run_action(admin_client, "block_users", [user])

        user.refresh_from_db()
        assert user.is_active is False
        assert not OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True).exists()
        entry = AuditLog.objects.get(user=user, action="BLOCK")
        assert entry.actor_type == "ADMIN"
        assert entry.changes["by"] == "boss@example.com"

    def test_unblock(self, admin_client, user):
        user.is_active = False
        user.save()
        run_action(admin_client, "unblock_users", [user])
        user.refresh_from_db()
        assert user.is_active is True

    def test_admin_cannot_block_themselves(self, admin_client):
        from apps.accounts.models import User

        boss = User.objects.get(email="boss@example.com")
        run_action(admin_client, "block_users", [boss])
        boss.refresh_from_db()
        assert boss.is_active is True

    def test_logout_everywhere(self, admin_client, user):
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

        from apps.accounts.auth import issue_tokens

        issue_tokens(user)
        issue_tokens(user)
        run_action(admin_client, "logout_everywhere", [user])
        assert not OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True).exists()
        user.refresh_from_db()
        assert user.is_active is True

    def test_export_csv(self, admin_client, user):
        res = run_action(admin_client, "export_csv", [user])
        assert res["Content-Type"].startswith("text/csv")
        body = res.content.decode("utf-8-sig")
        assert user.email in body.splitlines()[1]

    def test_announcement_asks_for_text_then_sends_to_active_users(self, admin_client, user, make_user):
        from apps.notifications.models import Notification

        blocked = make_user("blocked@example.com")
        blocked.is_active = False
        blocked.save()

        form = run_action(admin_client, "send_announcement", [user, blocked])
        assert form.status_code == 200
        assert "Объявление" in form.content.decode()
        assert not Notification.objects.exists()

        run_action(
            admin_client, "send_announcement", [user, blocked], apply="1", text="Сервер обновится в 22:00"
        )
        sent = Notification.objects.get()
        assert sent.user == user
        assert sent.message_key == "announcement"
        assert sent.params == {"text": "Сервер обновится в 22:00"}

    def test_empty_announcement_is_not_sent(self, admin_client, user):
        from apps.notifications.models import Notification

        res = run_action(admin_client, "send_announcement", [user], apply="1", text="   ")
        assert res.status_code == 200
        assert not Notification.objects.exists()

    def test_user_page_shows_profile_and_activity_link(self, admin_client, user):
        res = admin_client.get(reverse("admin:accounts_user_change", args=[user.pk]))
        html = res.content.decode()
        assert user.profile.display_name in html
        assert reverse("admin:common_auditlog_changelist") + f"?user__id__exact={user.pk}" in html

    def test_audit_log_filters_by_user(self, admin_client, user):
        url = reverse("admin:common_auditlog_changelist") + f"?user__id__exact={user.pk}"
        assert admin_client.get(url).status_code == 200


@pytest.mark.django_db
def test_user_added_in_admin_gets_profile_and_categories(admin_client):
    from apps.accounts.models import Category, User

    password = "An0ther-Str0ng-Pass"
    form = {"email": "friend@example.com", "password1": password, "password2": password}
    res = admin_client.post(reverse("admin:accounts_user_add"), form)
    assert res.status_code == 302
    friend = User.objects.get(email="friend@example.com")
    assert friend.profile.display_name == "friend"
    assert Category.objects.filter(user=friend).count() == 8
