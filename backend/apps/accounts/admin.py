import csv

from django.contrib import admin, messages
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from unfold.admin import ModelAdmin, StackedInline
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from apps.accounts import services
from apps.accounts.models import Category, Tag, User, UserProfile
from common.exceptions import DomainValidationError

admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass


class UserProfileInline(StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = "Профиль"
    fields = (
        "display_name",
        "timezone",
        "language",
        "theme",
        "telegram_chat_id",
        "onboarding_completed_at",
    )


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    inlines = [UserProfileInline]
    ordering = ("-date_joined",)
    list_display = ("email", "display_name", "is_active", "is_staff", "last_login", "date_joined", "activity")
    list_filter = ("is_active", "is_staff", "date_joined")
    list_select_related = ("profile",)
    search_fields = ("email", "profile__display_name")
    readonly_fields = ("last_login", "date_joined", "activity")
    actions = ["block_users", "unblock_users", "logout_everywhere", "send_announcement", "export_csv"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Status",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "email_verified_at",
                    "deletion_requested_at",
                )
            },
        ),
        ("Permissions", {"fields": ("groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined", "activity")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)

    def get_inlines(self, request, obj):
        return self.inlines if obj else []  # the profile is created right after the user is added

    def save_model(self, request, obj, form, change):
        if not change and obj.email_verified_at is None:
            obj.email_verified_at = timezone.now()  # the admin vouches for accounts they add
        super().save_model(request, obj, form, change)
        if not change:
            services.account_setup(user=obj, display_name=obj.email.split("@")[0])

    @admin.display(description="Имя", ordering="profile__display_name")
    def display_name(self, obj: User) -> str:
        profile = getattr(obj, "profile", None)
        return profile.display_name if profile else ""

    @admin.display(description="Журнал действий")
    def activity(self, obj: User) -> str:
        if not obj.pk:
            return "—"
        url = reverse("admin:common_auditlog_changelist") + f"?user__id__exact={obj.pk}"
        return format_html('<a href="{}" class="text-primary-600 font-semibold">Открыть</a>', url)

    @admin.action(description="Заблокировать (и выйти на всех устройствах)")
    def block_users(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        changed = sum(services.user_set_active(user=u, active=False, by=request.user) for u in queryset)
        self.message_user(request, f"Заблокировано: {changed}")
        if queryset.filter(pk=request.user.pk).exists():
            self.message_user(request, "Себя заблокировать нельзя.", messages.WARNING)

    @admin.action(description="Разблокировать")
    def unblock_users(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        changed = sum(services.user_set_active(user=u, active=True, by=request.user) for u in queryset)
        self.message_user(request, f"Разблокировано: {changed}")

    @admin.action(description="Выйти на всех устройствах")
    def logout_everywhere(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        for user in queryset:
            services.user_logout_everywhere(user=user, by=request.user)
        self.message_user(request, f"Сессии завершены: {queryset.count()}")

    @admin.action(description="Отправить объявление")
    def send_announcement(self, request: HttpRequest, queryset: QuerySet[User]) -> TemplateResponse | None:
        text = request.POST.get("text", "")
        error = ""
        if request.POST.get("apply"):
            try:
                sent = services.announcement_send(users=queryset, text=text, by=request.user)
            except DomainValidationError:
                error = f"Напишите текст объявления (до {services.ANNOUNCEMENT_MAX} символов)."
            else:
                self.message_user(request, f"Объявление отправлено: {sent}")
                return None
        context = {
            **self.admin_site.each_context(request),
            "title": "Объявление",
            "opts": self.model._meta,
            "users": queryset,
            "active_count": queryset.filter(is_active=True).count(),
            "selected": request.POST.getlist(ACTION_CHECKBOX_NAME),
            "checkbox_name": ACTION_CHECKBOX_NAME,
            "text": text,
            "error": error,
            "max_length": services.ANNOUNCEMENT_MAX,
        }
        return TemplateResponse(request, "admin/accounts/user/announcement.html", context)

    @admin.action(description="Выгрузить в CSV")
    def export_csv(self, request: HttpRequest, queryset: QuerySet[User]) -> HttpResponse:
        stamp = timezone.now().strftime("%Y%m%d-%H%M")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="lifeos-users-{stamp}.csv"'
        response.write("﻿")  # BOM so Excel opens Cyrillic correctly
        writer = csv.writer(response)
        writer.writerow(["email", "name", "active", "staff", "joined", "last_login"])
        for user in queryset.select_related("profile"):
            writer.writerow(
                [
                    user.email,
                    self.display_name(user),
                    user.is_active,
                    user.is_staff,
                    user.date_joined.isoformat(),
                    user.last_login.isoformat() if user.last_login else "",
                ]
            )
        return response


@admin.register(UserProfile)
class UserProfileAdmin(ModelAdmin):
    list_display = ("display_name", "user", "timezone", "language")
    search_fields = ("display_name", "user__email")


@admin.register(Category)
class CategoryAdmin(ModelAdmin):
    list_display = ("name", "scope", "user", "is_archived")
    search_fields = ("name", "user__email")


@admin.register(Tag)
class TagAdmin(ModelAdmin):
    list_display = ("name", "user")
    search_fields = ("name", "user__email")
