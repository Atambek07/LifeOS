"""Write-side business operations for identity and reference data."""

from __future__ import annotations

import json
from datetime import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.accounts import email_codes
from apps.accounts.models import Category, CategoryScope, Tag, User, UserProfile, name_key
from common.audit import audit, diff
from common.exceptions import (
    ConflictError,
    DomainValidationError,
    ForbiddenError,
    LifeOSError,
    UnauthorizedError,
)
from common.models import ActorType
from common.time import is_valid_timezone, now

# (system_key, default English name, color). Names are translated in the UI by system_key.
DEFAULT_CATEGORIES: list[tuple[str, str, str]] = [
    ("work", "Work", "#3B82F6"),
    ("study", "Study", "#8B5CF6"),
    ("health", "Health", "#10B981"),
    ("sport", "Sport", "#F97316"),
    ("personal", "Personal", "#EC4899"),
    ("rest", "Rest", "#14B8A6"),
    ("household", "Household", "#A16207"),
    ("social", "Social", "#EAB308"),
]


def _validate_timezone(tz: str) -> None:
    if not is_valid_timezone(tz):
        raise DomainValidationError(details={"timezone": ["Unknown time zone."]})


@transaction.atomic
def user_register(
    *,
    email: str,
    password: str,
    display_name: str,
    timezone: str = "UTC",
    language: str = "ru",
) -> User:
    if not settings.REGISTRATION_OPEN:
        raise ForbiddenError("Registration is closed.", code="REGISTRATION_CLOSED")
    _validate_timezone(timezone)
    email = email.strip().lower()
    if User.objects.filter(email=email).exists():
        raise ConflictError("An account with this email already exists.", code="EMAIL_TAKEN")

    candidate = User(email=email)
    try:
        password_validation.validate_password(password, user=candidate)
    except DjangoValidationError as exc:
        raise DomainValidationError(details={"password": list(exc.messages)}) from exc

    user = _create_account(
        email=email, password=password, display_name=display_name, timezone=timezone, language=language
    )
    audit(user=user, entity_type="user", entity_id=user.id, action="REGISTER")
    return user


def _create_account(
    *,
    email: str,
    password: str | None,
    display_name: str,
    timezone: str,
    language: str,
    verified: bool = True,
) -> User:
    """User + profile + default categories. `password=None` makes an account without a password.

    Only an email sign-up starts unverified (and inactive) until its code is entered.
    """
    try:
        user = User.objects.create_user(
            email=email, password=password, email_verified_at=now() if verified else None
        )
    except IntegrityError as exc:  # concurrent registration with the same email
        raise ConflictError("An account with this email already exists.", code="EMAIL_TAKEN") from exc
    account_setup(user=user, display_name=display_name, timezone=timezone, language=language)
    return user


def account_setup(*, user: User, display_name: str, timezone: str = "UTC", language: str = "ru") -> None:
    """Profile and default categories every account needs (also for users added in the admin)."""
    UserProfile.objects.create(
        user=user, display_name=display_name.strip(), timezone=timezone, language=language
    )
    Category.objects.bulk_create(
        Category(
            user=user,
            scope=CategoryScope.ANY,
            name=name,
            name_key=name_key(name),  # bulk_create bypasses Model.save()
            system_key=key,
            color=color,
            sort_order=i,
        )
        for i, (key, name, color) in enumerate(DEFAULT_CATEGORIES)
    )


GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def google_claims(credential: str) -> dict[str, Any]:
    """Ask Google to verify a Sign-In ID token (signature, expiry) and return its claims.

    shortcut: one HTTPS call to Google per sign-in; switch to local JWKS verification (google-auth)
    if sign-ins become frequent.
    """
    url = f"{GOOGLE_TOKENINFO_URL}?{urlencode({'id_token': credential})}"
    try:
        # Fixed https URL, so the scheme check does not apply.
        with urlopen(url, timeout=10) as res:  # noqa: S310  # nosec B310
            data = json.load(res)
    except HTTPError as exc:  # Google answers 400 for invalid or expired tokens
        raise UnauthorizedError("Google sign-in failed.", code="GOOGLE_TOKEN_INVALID") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise LifeOSError(
            "Google is not reachable, try again.", code="GOOGLE_UNAVAILABLE", status_code=503
        ) from exc
    if not isinstance(data, dict):
        raise UnauthorizedError("Google sign-in failed.", code="GOOGLE_TOKEN_INVALID")
    return data


@transaction.atomic
def user_google_sign_in(*, credential: str, timezone: str = "UTC", language: str = "ru") -> User:
    """Sign in with a Google ID token; creates the account on first sign-in.

    Google has verified the email, so this works even when password registration is closed.
    """
    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        raise ForbiddenError("Google sign-in is not configured.", code="GOOGLE_DISABLED")
    claims = google_claims(credential)
    email = str(claims.get("email") or "").strip().lower()
    if (
        claims.get("aud") != client_id
        or claims.get("iss") not in GOOGLE_ISSUERS
        or str(claims.get("email_verified")).lower() != "true"
        or not email
    ):
        raise UnauthorizedError("Google sign-in failed.", code="GOOGLE_TOKEN_INVALID")

    user = User.objects.filter(email=email).first()
    if user is None:
        _validate_timezone(timezone)
        name = str(claims.get("name") or "").strip() or email.split("@")[0]
        user = _create_account(
            email=email, password=None, display_name=name[:80], timezone=timezone, language=language
        )
        audit(user=user, entity_type="user", entity_id=user.id, action="REGISTER")
    elif _is_pending(user):
        # Whoever signed up with this email never proved owning it; Google just did, so the
        # owner gets the account and the unproven password is dropped.
        user.is_active = True
        user.set_unusable_password()
    if user.email_verified_at is None:
        user.email_verified_at = now()
        user.save()
    if not user.is_active:
        raise UnauthorizedError("Google sign-in failed.", code="GOOGLE_TOKEN_INVALID")
    audit(user=user, entity_type="user", entity_id=user.id, action="LOGIN")
    return user


PROFILE_FIELDS = {
    "display_name",
    "timezone",
    "language",
    "time_format",
    "date_format",
    "week_start",
    "theme",
    "day_start_time",
    "day_end_time",
    "pomodoro_settings",
    "overload_threshold_minutes",
    "telegram_chat_id",
    "telegram_morning",
    "telegram_evening",
}


@transaction.atomic
def profile_update(*, user: User, data: dict[str, Any]) -> UserProfile:
    profile = UserProfile.objects.select_for_update().get(user=user)
    data = {k: v for k, v in data.items() if k in PROFILE_FIELDS}
    chat = data.get("telegram_chat_id")
    if chat and UserProfile.objects.filter(telegram_chat_id=chat).exclude(user=user).exists():
        raise DomainValidationError(details={"telegram_chat_id": ["This chat is linked to another account."]})
    if "timezone" in data:
        _validate_timezone(data["timezone"])

    start = data.get("day_start_time", profile.day_start_time)
    end = data.get("day_end_time", profile.day_end_time)
    if _as_time(end) <= _as_time(start):
        raise DomainValidationError(details={"day_end_time": ["Day end must be later than day start."]})

    changes = diff(profile, data)
    for field, value in data.items():
        setattr(profile, field, value)
    profile.save()
    if changes:
        audit(user=user, entity_type="user_profile", entity_id=user.id, action="UPDATE", changes=changes)
    return profile


def _as_time(value: Any) -> Any:
    if isinstance(value, str):
        return time.fromisoformat(value)
    return value


@transaction.atomic
def onboarding_complete(*, user: User) -> UserProfile:
    profile = UserProfile.objects.select_for_update().get(user=user)
    if profile.onboarding_completed_at is None:
        profile.onboarding_completed_at = now()
        profile.save(update_fields=["onboarding_completed_at", "updated_at"])
    return profile


@transaction.atomic
def password_change(*, user: User, old_password: str, new_password: str) -> None:
    if not user.check_password(old_password):
        raise DomainValidationError(details={"old_password": ["Current password is incorrect."]})
    try:
        password_validation.validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise DomainValidationError(details={"new_password": list(exc.messages)}) from exc
    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    revoke_all_refresh_tokens(user=user)
    audit(user=user, entity_type="user", entity_id=user.id, action="PASSWORD_CHANGE")


# --- Sign-up with an email code, password reset ----------------------------------------


def _is_pending(user: User) -> bool:
    """Signed up with a password but never entered the emailed code (blocked users are verified)."""
    return not user.is_active and user.email_verified_at is None


def _language(user: User) -> str:
    profile = getattr(user, "profile", None)
    return profile.language if profile else "ru"


@transaction.atomic
def signup(
    *, email: str, password: str, display_name: str, timezone: str = "UTC", language: str = "ru"
) -> str:
    """Create (or refresh) an inactive account and email a code; the code activates it.

    Signing up again before verifying replaces the password: an unverified account proves
    nothing, and the code only reaches the real owner of the address.
    """
    if not settings.REGISTRATION_OPEN:
        raise ForbiddenError("Registration is closed.", code="REGISTRATION_CLOSED")
    _validate_timezone(timezone)
    email = email.strip().lower()
    user = User.objects.select_related("profile").filter(email=email).first()
    if user is not None and not _is_pending(user):
        raise ConflictError("An account with this email already exists.", code="EMAIL_TAKEN")
    try:
        password_validation.validate_password(password, user=user or User(email=email))
    except DjangoValidationError as exc:
        raise DomainValidationError(details={"password": list(exc.messages)}) from exc

    if user is None:
        user = _create_account(
            email=email,
            password=password,
            display_name=display_name,
            timezone=timezone,
            language=language,
            verified=False,
        )
        user.is_active = False
        user.save(update_fields=["is_active"])
        audit(user=user, entity_type="user", entity_id=user.id, action="REGISTER")
    else:
        user.set_password(password)
        user.save(update_fields=["password"])
        UserProfile.objects.filter(user=user).update(
            display_name=display_name.strip(), timezone=timezone, language=language
        )
    email_codes.send_code(email=email, purpose=email_codes.VERIFY, language=language)
    return email


def verification_resend(*, email: str) -> None:
    """Send a new confirmation code; silent for unknown or already confirmed addresses."""
    user = User.objects.select_related("profile").filter(email=email.strip().lower()).first()
    if user is not None and _is_pending(user):
        email_codes.send_code(email=user.email, purpose=email_codes.VERIFY, language=_language(user))


@transaction.atomic
def email_verify(*, email: str, code: str) -> User:
    user = User.objects.filter(email=email.strip().lower()).first()
    if user is None or not _is_pending(user):
        raise email_codes.CodeError()
    email_codes.check_code(email=user.email, purpose=email_codes.VERIFY, code=code)
    user.is_active = True
    user.email_verified_at = now()
    user.save(update_fields=["is_active", "email_verified_at"])
    audit(user=user, entity_type="user", entity_id=user.id, action="EMAIL_VERIFIED")
    return user


def password_reset_request(*, email: str) -> None:
    """Email a reset code to an active account; silent otherwise so addresses cannot be probed."""
    user = User.objects.select_related("profile").filter(email=email.strip().lower(), is_active=True).first()
    if user is None:
        return
    try:
        email_codes.send_code(email=user.email, purpose=email_codes.RESET, language=_language(user))
    except email_codes.CodeTooSoon:
        return  # the previous code is still valid; answering differently would reveal the account


@transaction.atomic
def password_reset_confirm(*, email: str, code: str, new_password: str) -> User:
    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if user is None:
        raise email_codes.CodeError()
    try:  # validate first: a weak password must not burn the code
        password_validation.validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise DomainValidationError(details={"new_password": list(exc.messages)}) from exc
    email_codes.check_code(email=user.email, purpose=email_codes.RESET, code=code)
    user.set_password(new_password)
    if user.email_verified_at is None:
        user.email_verified_at = now()
    user.save()
    revoke_all_refresh_tokens(user=user)
    audit(user=user, entity_type="user", entity_id=user.id, action="PASSWORD_RESET")
    return user


def login_unverified(*, email: str, password: str) -> bool:
    """True (and a fresh code is on its way) when the password is right but the email is unconfirmed."""
    user = User.objects.select_related("profile").filter(email=email.strip().lower()).first()
    if user is None or not _is_pending(user) or not user.check_password(password):
        return False
    try:
        email_codes.send_code(email=user.email, purpose=email_codes.VERIFY, language=_language(user))
    except email_codes.CodeTooSoon:
        pass  # the code sent a moment ago still works
    return True


def revoke_all_refresh_tokens(*, user: User) -> None:
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


# --- Admin operations ------------------------------------------------------------------

ANNOUNCEMENT_MAX = 500


def _admin_audit(user: User, action: str, by: User) -> None:
    audit(
        user=user,
        entity_type="user",
        entity_id=user.id,
        action=action,
        changes={"by": by.email},
        actor_type=ActorType.ADMIN,
    )


@transaction.atomic
def user_set_active(*, user: User, active: bool, by: User) -> bool:
    """Block or unblock an account. Blocking also signs the person out on every device.

    Returns False when nothing changed; an admin can never block themselves.
    """
    if user.pk == by.pk or user.is_active == active:
        return False
    user.is_active = active
    user.save(update_fields=["is_active"])
    if not active:
        revoke_all_refresh_tokens(user=user)
    _admin_audit(user, "UNBLOCK" if active else "BLOCK", by)
    return True


def user_logout_everywhere(*, user: User, by: User) -> None:
    revoke_all_refresh_tokens(user=user)
    _admin_audit(user, "LOGOUT_ALL", by)


def announcement_send(*, users: QuerySet[User], text: str, by: User) -> int:
    """Send an in-app (and Telegram, if linked) notification to every active user in `users`."""
    from apps.notifications.services import notification_create

    text = text.strip()
    if not text or len(text) > ANNOUNCEMENT_MAX:
        raise DomainValidationError(details={"text": [f"From 1 to {ANNOUNCEMENT_MAX} characters."]})
    sent = 0
    for user in users.filter(is_active=True):
        notification_create(user=user, type="announcement", message_key="announcement", params={"text": text})
        sent += 1
    audit(
        user=by,
        entity_type="user",
        entity_id=by.id,
        action="ANNOUNCE",
        changes={"recipients": sent},
        actor_type=ActorType.ADMIN,
    )
    return sent


# --- Categories --------------------------------------------------------------------


def _name_conflict(field: str = "name") -> DomainValidationError:
    return DomainValidationError(details={field: ["An item with this name already exists."]})


def _ensure_unique_name(qs: Any, name: str, exclude_id: Any = None) -> None:
    """Friendly 400 before hitting the DB; the unique index on name_key is the race-safe guarantee."""
    if exclude_id is not None:
        qs = qs.exclude(id=exclude_id)
    if qs.filter(name_key=name_key(name)).exists():
        raise _name_conflict()


def category_create(*, user: User, **data: Any) -> Category:
    _ensure_unique_name(
        Category.objects.filter(user=user, scope=data.get("scope", CategoryScope.ANY), is_archived=False),
        data["name"],
    )
    try:
        with transaction.atomic():
            category = Category.objects.create(user=user, **data)
    except IntegrityError as exc:
        raise _name_conflict() from exc
    audit(user=user, entity_type="category", entity_id=category.id, action="CREATE")
    return category


def category_update(*, user: User, category: Category, data: dict[str, Any]) -> Category:
    if "name" in data and category.system_key and data["name"] != category.name:
        data["is_name_custom"] = True
    if "name" in data:
        _ensure_unique_name(
            Category.objects.filter(user=user, scope=category.scope, is_archived=False),
            data["name"],
            exclude_id=category.id,
        )
    changes = diff(category, data)
    for field, value in data.items():
        setattr(category, field, value)
    try:
        with transaction.atomic():
            category.save()
    except IntegrityError as exc:
        raise _name_conflict() from exc
    if changes:
        audit(user=user, entity_type="category", entity_id=category.id, action="UPDATE", changes=changes)
    return category


def category_archive(*, user: User, category: Category) -> None:
    """Archiving keeps history intact (BR-004): linked records keep their category."""
    category.is_archived = True
    category.save(update_fields=["is_archived", "updated_at"])
    audit(user=user, entity_type="category", entity_id=category.id, action="ARCHIVE")


# --- Tags ----------------------------------------------------------------------------


def tag_create(*, user: User, **data: Any) -> Tag:
    _ensure_unique_name(Tag.objects.filter(user=user), data["name"])
    try:
        with transaction.atomic():
            tag = Tag.objects.create(user=user, **data)
    except IntegrityError as exc:
        raise _name_conflict() from exc
    return tag


def tag_update(*, user: User, tag: Tag, data: dict[str, Any]) -> Tag:
    if "name" in data:
        _ensure_unique_name(Tag.objects.filter(user=user), data["name"], exclude_id=tag.id)
    for field, value in data.items():
        setattr(tag, field, value)
    try:
        with transaction.atomic():
            tag.save()
    except IntegrityError as exc:
        raise _name_conflict() from exc
    return tag


def tag_delete(*, user: User, tag: Tag) -> None:
    tag.delete()
