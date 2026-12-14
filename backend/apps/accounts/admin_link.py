"""One-click admin sign-in: a 60-second, single-use link minted on the server.

Only someone who can run manage.py on the server (over SSH) can mint a link, and that person can
already do anything, so the link adds no new trust; it only spares typing a password. The token is
signed with SECRET_KEY and bound to last_login, which changes when the link is used, so it works once.
"""

from __future__ import annotations

from django.contrib.auth import login
from django.core import signing
from django.http import HttpRequest, HttpResponseRedirect
from django.urls import reverse

from apps.accounts.models import User
from common.audit import audit
from common.models import ActorType

SALT = "lifeos.admin-link"
MAX_AGE_SECONDS = 60


def _stamp(user: User) -> str:
    return user.last_login.isoformat() if user.last_login else ""


def admin_link_path(user: User) -> str:
    token = signing.dumps({"u": str(user.pk), "l": _stamp(user)}, salt=SALT, compress=True)
    return reverse("admin-link", args=[token])


def admin_link_login(request: HttpRequest, token: str) -> HttpResponseRedirect:
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE_SECONDS)
    except signing.BadSignature:  # also covers SignatureExpired
        return HttpResponseRedirect(reverse("admin:login"))
    user = User.objects.filter(pk=data.get("u"), is_active=True, is_staff=True).first()
    if user is None or _stamp(user) != data.get("l"):
        return HttpResponseRedirect(reverse("admin:login"))
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")  # updates last_login
    audit(
        user=user,
        entity_type="user",
        entity_id=user.id,
        action="LOGIN",
        changes={"via": "admin_link"},
        actor_type=ActorType.ADMIN,
    )
    return HttpResponseRedirect(reverse("admin:index"))
