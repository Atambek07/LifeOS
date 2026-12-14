"""Six-digit codes sent by email: confirm a new account, reset a password.

A code lives 10 minutes, is used once, survives at most 5 wrong guesses, and a new one can be
requested after a minute. Only an HMAC of the code is kept, in the cache (Redis in production).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from rest_framework import status

from common.exceptions import LifeOSError

logger = logging.getLogger(__name__)

VERIFY = "verify"
RESET = "reset"
TTL_SECONDS = 10 * 60
RESEND_AFTER_SECONDS = 60
MAX_ATTEMPTS = 5

TEXTS = {
    "ru": {
        VERIFY: "LifeOS: код подтверждения",
        RESET: "LifeOS: код для смены пароля",
        "body": (
            "Ваш код: {code}\n\n"
            "Он действует 10 минут. Если вы ничего не запрашивали, просто удалите это письмо."
        ),
    },
    "en": {
        VERIFY: "LifeOS: confirmation code",
        RESET: "LifeOS: password reset code",
        "body": (
            "Your code: {code}\n\n"
            "It is valid for 10 minutes. If you did not ask for it, just delete this email."
        ),
    },
    "ky": {
        VERIFY: "LifeOS: ырастоо коду",
        RESET: "LifeOS: сырсөздү алмаштыруу коду",
        "body": (
            "Сиздин код: {code}\n\nАл 10 мүнөт жарактуу. Эгер сиз сурабасаңыз, бул катты өчүрүп салыңыз."  # noqa: RUF001
        ),
    },
}


class CodeError(LifeOSError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "CODE_INVALID"
    message = "The code is wrong."


class CodeTooSoon(LifeOSError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "CODE_TOO_SOON"
    message = "A new code can be requested in a minute."


class EmailUnavailable(LifeOSError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "EMAIL_UNAVAILABLE"
    message = "Could not send the email, try again later."


def _key(purpose: str, email: str) -> str:
    return f"lifeos:email-code:{purpose}:{email}"


def _digest(purpose: str, email: str, code: str) -> str:
    message = f"{purpose}:{email}:{code}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def send_code(*, email: str, purpose: str, language: str = "ru") -> None:
    """Email a fresh code; raises CodeTooSoon within a minute of the previous one."""
    key = _key(purpose, email)
    entry = cache.get(key)
    now = time.time()
    if entry and now - entry["sent_at"] < RESEND_AFTER_SECONDS:
        raise CodeTooSoon()
    code = f"{secrets.randbelow(10**6):06d}"
    cache.set(
        key,
        {
            "digest": _digest(purpose, email, code),
            "attempts": 0,
            "sent_at": now,
            "expires_at": now + TTL_SECONDS,
        },
        TTL_SECONDS,
    )
    texts = TEXTS.get(language, TEXTS["ru"])
    try:
        send_mail(texts[purpose], texts["body"].format(code=code), None, [email])
    except (OSError, ValueError) as exc:  # smtplib errors are OSError subclasses
        cache.delete(key)
        logger.error("sending %s code failed: %s", purpose, exc)
        raise EmailUnavailable() from exc


def check_code(*, email: str, purpose: str, code: str) -> None:
    """Accept the code once; wrong guesses count, and the fifth burns it."""
    key = _key(purpose, email)
    entry = cache.get(key)
    now = time.time()
    if not entry or now >= entry["expires_at"]:
        cache.delete(key)
        raise CodeError("The code has expired, request a new one.", code="CODE_EXPIRED")
    if hmac.compare_digest(entry["digest"], _digest(purpose, email, code)):
        cache.delete(key)
        return
    entry["attempts"] += 1
    if entry["attempts"] >= MAX_ATTEMPTS:
        cache.delete(key)
        raise CodeError("Too many wrong codes, request a new one.", code="CODE_TOO_MANY_ATTEMPTS")
    cache.set(key, entry, max(1, int(entry["expires_at"] - now)))
    raise CodeError()
