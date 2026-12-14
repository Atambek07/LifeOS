"""Admin for every LifeOS model that has no hand-written ModelAdmin.

apps.dashboard is the last LifeOS app, so autodiscover imports this module after every other
admin.py and it only fills the gaps.
"""

from __future__ import annotations

from django.apps import apps
from django.contrib import admin
from django.db import models
from unfold.admin import ModelAdmin

LABEL_FIELDS = ("title", "name", "display_name", "type", "status", "user", "created_at")
SEARCH_FIELDS = ("title", "name", "display_name")


def generic_admin(model: type[models.Model]) -> type[ModelAdmin]:
    fields = model._meta.concrete_fields
    names = {f.name for f in fields}
    shown = [n for n in LABEL_FIELDS if n in names][:5]
    attrs = {
        "list_display": ["__str__", *shown] if not set(shown) & set(SEARCH_FIELDS) else shown,
        "list_filter": [f.name for f in fields if f.choices or isinstance(f, models.BooleanField)][:4],
        "search_fields": [n for n in SEARCH_FIELDS if n in names]
        + (["user__email"] if "user" in names else []),
        "raw_id_fields": [f.name for f in fields if isinstance(f, models.ForeignKey)],
        "list_select_related": ["user"] if "user" in names else False,
        "date_hierarchy": "created_at" if "created_at" in names else None,
    }
    return type(f"{model.__name__}Admin", (ModelAdmin,), attrs)


for _model in apps.get_models():
    if _model.__module__.startswith(("apps.", "common.")) and not admin.site.is_registered(_model):
        admin.site.register(_model, generic_admin(_model))
