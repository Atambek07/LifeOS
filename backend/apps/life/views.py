"""HTTP layer of the life areas: the same data and services the Telegram bot uses."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.life import services
from apps.life.models import CategoryLimit, Contact, Exam, Expense, ExpenseCategory, Income, SleepRating
from apps.life.telegram import sleep_stats
from apps.prayers.models import PrayerSettings
from common.exceptions import NotFoundError
from common.idempotency import idempotent
from common.time import now

SLEEP_DAYS = 14


def _get(model, user, pk):
    try:
        return model.objects.get(user=user, id=pk)
    except (model.DoesNotExist, ValueError) as exc:
        raise NotFoundError() from exc


def _input(cls: type[serializers.Serializer], request: Request, **kw: Any) -> dict[str, Any]:
    s = cls(data=request.data, **kw)
    s.is_valid(raise_exception=True)
    return dict(s.validated_data)


class ExamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exam
        fields = ["id", "subject", "date", "tickets_total", "tickets_done", "prep_minutes", "prep_days"]


def _exam_out(user, exam: Exam) -> dict[str, Any]:
    from apps.schedule.selectors import events_in_range

    prep = services.exam_events(user, exam, prep_only=True)
    hi = datetime.combine(exam.date, time.min, tzinfo=services._tz(user))
    # the subject at a word start, so "Art" does not match "Startup"
    word = re.compile(rf"(?<!\w){re.escape(exam.subject.lower())}")
    classes = [
        e
        for e in events_in_range(user, now(), hi, include_cancelled=False)
        if e.time_type == "FIXED" and not e.all_day and word.search(e.title.lower())
    ]
    return {
        **ExamSerializer(exam).data,
        "prep": [{"id": e.id, "start_at": e.start_at, "end_at": e.end_at, "status": e.status} for e in prep],
        "classes_left": len(classes),
    }


class ExpenseSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Expense
        fields = ["id", "amount", "category", "category_label", "note", "spent_on"]


class IncomeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Income
        fields = ["id", "amount", "note", "received_on"]


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["id", "name", "birthday", "every_days", "last_contact"]


class ExamWrite(serializers.Serializer):
    subject = serializers.CharField(max_length=120)
    date = serializers.DateField()
    tickets_total = serializers.IntegerField(min_value=0, max_value=500, default=0)


class ExamEdit(serializers.Serializer):
    subject = serializers.CharField(max_length=120, required=False)
    date = serializers.DateField(required=False)
    tickets_total = serializers.IntegerField(min_value=0, max_value=500, required=False)
    tickets_done = serializers.IntegerField(min_value=0, max_value=500, required=False)
    prep_minutes = serializers.IntegerField(min_value=15, max_value=480, required=False)
    prep_days = serializers.IntegerField(min_value=1, max_value=60, required=False)


class ExpenseWrite(serializers.Serializer):
    amount = serializers.CharField(max_length=20)
    note = serializers.CharField(max_length=200, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=ExpenseCategory.choices, required=False)


class ExpenseEdit(serializers.Serializer):
    amount = serializers.CharField(max_length=20, required=False)
    note = serializers.CharField(max_length=200, allow_blank=True, required=False)
    category = serializers.ChoiceField(choices=ExpenseCategory.choices, required=False)
    spent_on = serializers.DateField(required=False)


class IncomeWrite(serializers.Serializer):
    amount = serializers.CharField(max_length=20)
    note = serializers.CharField(max_length=200, allow_blank=True, default="")
    received_on = serializers.DateField(required=False)


LIMIT = {"max_digits": 12, "decimal_places": 2, "min_value": Decimal(0), "max_value": Decimal("10000000")}


class BudgetWrite(serializers.Serializer):
    monthly_limit = serializers.DecimalField(**LIMIT, required=False)
    # category → limit; 0 removes the category limit
    category_limits = serializers.DictField(child=serializers.DecimalField(**LIMIT), required=False)

    def validate_category_limits(self, value: dict) -> dict:
        bad = set(value) - set(ExpenseCategory.values)
        if bad:
            raise serializers.ValidationError(f"Unknown categories: {', '.join(sorted(bad))}.")
        return value


class SleepWrite(serializers.Serializer):
    date = serializers.DateField()
    quality = serializers.IntegerField(min_value=1, max_value=3)


class ContactWrite(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    birthday = serializers.RegexField(r"^\d{1,2}\.\d{1,2}$", required=False, allow_blank=True)
    every_days = serializers.IntegerField(min_value=1, max_value=365, required=False, allow_null=True)


class LifeView(APIView):
    """Everything the «Жизнь» page shows, in one request."""

    @extend_schema(responses={200: dict})
    def get(self, request: Request) -> Response:
        user = request.user
        day = services.today(user)
        b = services.budget(user)
        total, by_cat = services.month_spent(user)
        first = day.replace(day=1)
        prev_first = (first - timedelta(days=1)).replace(day=1)
        prev_total, _ = services.month_spent(user, prev_first)
        # the same number of days into last month, for a fair "so far" comparison
        prev_cut = min(prev_first + timedelta(days=day.day - 1), first - timedelta(days=1))
        prev_same_day = Expense.objects.filter(
            user=user, spent_on__gte=prev_first, spent_on__lte=prev_cut
        ).aggregate(s=Sum("amount"))["s"] or Decimal(0)
        month_qs = Expense.objects.filter(user=user, spent_on__gte=first)
        labels = dict(ExpenseCategory.choices)
        contacts = [
            {
                **ContactSerializer(c).data,
                "due": dict(zip(("kind", "days"), d, strict=True))
                if (d := services.contact_due(c, day))
                else None,
                "next_birthday": services.next_birthday(c.birthday, day) if c.birthday else None,
            }
            for c in Contact.objects.filter(user=user)
        ]
        return Response(
            {
                "today": day,
                "exams": [_exam_out(user, x) for x in Exam.objects.filter(user=user, date__gte=day)],
                "money": {
                    "currency": b.currency,
                    "monthly_limit": b.monthly_limit,
                    "month_total": total,
                    "today_total": services.day_spent(user, day),
                    "by_category": [
                        {"category": c, "label": labels.get(c, c), "total": t} for c, t in by_cat
                    ],
                    "expenses": ExpenseSerializer(month_qs, many=True).data,
                    "prev_month_total": prev_total,
                    "prev_month_same_day": prev_same_day,
                    "daily": [
                        {"date": r["spent_on"], "total": r["total"]}
                        for r in month_qs.order_by().values("spent_on").annotate(total=Sum("amount"))
                    ],
                    "category_limits": {
                        r.category: r.monthly_limit for r in CategoryLimit.objects.filter(user=user)
                    },
                    "month_income": services.month_income(user, first),
                    "incomes": IncomeSerializer(
                        Income.objects.filter(user=user, received_on__gte=first), many=True
                    ).data,
                },
                "sleep": list(
                    SleepRating.objects.filter(user=user, date__gt=day - timedelta(days=SLEEP_DAYS))
                    .order_by("date")
                    .values("date", "quality")
                ),
                "sleep_effect": sleep_stats(user.profile),
                "contacts": contacts,
            }
        )


class ExamListView(APIView):
    @extend_schema(request=ExamWrite, responses={201: dict})
    @idempotent
    def post(self, request: Request) -> Response:
        d = _input(ExamWrite, request)
        exam, blocks = services.exam_add(request.user, d["subject"], d["date"], d["tickets_total"])
        return Response(
            {"exam": _exam_out(request.user, exam), "blocks": blocks}, status=status.HTTP_201_CREATED
        )


class ExamDetailView(APIView):
    @extend_schema(request=ExamEdit, responses={200: dict})
    def patch(self, request: Request, pk: str) -> Response:
        exam = _get(Exam, request.user, pk)
        blocks = services.exam_update(request.user, exam, _input(ExamEdit, request))
        return Response({"exam": _exam_out(request.user, exam), "blocks": blocks})

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: str) -> Response:
        services.exam_delete(request.user, _get(Exam, request.user, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExpenseListView(APIView):
    @extend_schema(request=ExpenseWrite, responses={201: ExpenseSerializer})
    @idempotent
    def post(self, request: Request) -> Response:
        d = _input(ExpenseWrite, request)
        e = services.expense_add(request.user, d["amount"], d["note"])
        if d.get("category") and d["category"] != e.category:
            e.category = d["category"]
            e.save(update_fields=["category", "updated_at"])
        return Response(ExpenseSerializer(e).data, status=status.HTTP_201_CREATED)


class ExpenseDetailView(APIView):
    @extend_schema(request=ExpenseEdit, responses={200: ExpenseSerializer})
    def patch(self, request: Request, pk: str) -> Response:
        e = _get(Expense, request.user, pk)
        d = _input(ExpenseEdit, request)
        if "amount" in d:
            d["amount"] = services.parse_amount(d["amount"])
        if d.get("spent_on") and d["spent_on"] > services.today(request.user):
            raise serializers.ValidationError({"spent_on": ["The date is in the future."]})
        for k, v in d.items():
            setattr(e, k, v.strip() if k == "note" else v)
        e.save()
        return Response(ExpenseSerializer(e).data)

    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: str) -> Response:
        _get(Expense, request.user, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BudgetView(APIView):
    @extend_schema(request=BudgetWrite, responses={200: dict})
    @method_decorator(transaction.atomic)
    def put(self, request: Request) -> Response:
        b = services.budget(request.user)
        d = _input(BudgetWrite, request)
        if not d:
            raise serializers.ValidationError({"monthly_limit": ["Nothing to change."]})
        if "monthly_limit" in d:
            b.monthly_limit = d["monthly_limit"]
            b.save(update_fields=["monthly_limit", "updated_at"])
        for cat, limit in d.get("category_limits", {}).items():
            if limit:
                CategoryLimit.objects.update_or_create(
                    user=request.user, category=cat, defaults={"monthly_limit": limit}
                )
            else:
                CategoryLimit.objects.filter(user=request.user, category=cat).delete()
        return Response({"monthly_limit": b.monthly_limit, "currency": b.currency})


class IncomeListView(APIView):
    @extend_schema(request=IncomeWrite, responses={201: IncomeSerializer})
    @idempotent
    def post(self, request: Request) -> Response:
        d = _input(IncomeWrite, request)
        day = d.get("received_on") or services.today(request.user)
        if day > services.today(request.user):
            raise serializers.ValidationError({"received_on": ["The date is in the future."]})
        row = Income.objects.create(
            user=request.user,
            amount=services.parse_amount(d["amount"]),
            note=d["note"].strip(),
            received_on=day,
        )
        return Response(IncomeSerializer(row).data, status=status.HTTP_201_CREATED)


class IncomeDetailView(APIView):
    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: str) -> Response:
        _get(Income, request.user, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SleepView(APIView):
    @extend_schema(request=SleepWrite, responses={200: dict})
    def put(self, request: Request) -> Response:
        d = _input(SleepWrite, request)
        if d["date"] > services.today(request.user):
            raise serializers.ValidationError({"date": ["The date is in the future."]})
        row = services.sleep_rate(request.user, d["date"], d["quality"])
        return Response({"date": row.date, "quality": row.quality})


class ContactListView(APIView):
    @extend_schema(request=ContactWrite, responses={201: ContactSerializer})
    @idempotent
    def post(self, request: Request) -> Response:
        d = _input(ContactWrite, request)
        c = services.contact_add(request.user, d["name"], d.get("birthday") or None, d.get("every_days"))
        return Response(ContactSerializer(c).data, status=status.HTTP_201_CREATED)


class ContactDetailView(APIView):
    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: str) -> Response:
        _get(Contact, request.user, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContactTouchView(APIView):
    """«Пообщались сегодня»."""

    @extend_schema(request=None, responses={200: ContactSerializer})
    def post(self, request: Request, pk: str) -> Response:
        c = services.contact_touched(request.user, _get(Contact, request.user, pk))
        return Response(ContactSerializer(c).data)


# ---------------------------------------------------------------- spiritual


class PrayerSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrayerSettings
        fields = [
            "enabled",
            "city",
            "latitude",
            "longitude",
            "asr_factor",
            "juma",
            "juma_start",
            "reminder_minutes",
            "azkar",
            "ramadan_start",
            "ramadan_end",
        ]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start = attrs.get("ramadan_start", getattr(self.instance, "ramadan_start", None))
        end = attrs.get("ramadan_end", getattr(self.instance, "ramadan_end", None))
        if bool(start) != bool(end) or (start and end and end < start):
            raise serializers.ValidationError({"ramadan_end": ["Set both days, the end after the start."]})
        return attrs


class QuranWrite(serializers.Serializer):
    pages = serializers.IntegerField(min_value=1, max_value=604)


def _spirit(user) -> dict[str, Any]:
    from apps.prayers.calc import prayer_times

    s, _ = PrayerSettings.objects.get_or_create(user=user)
    day = services.today(user)
    t = prayer_times(
        day,
        lat=s.latitude,
        lng=s.longitude,
        tz=user.profile.timezone,
        fajr_angle=s.fajr_angle,
        isha_angle=s.isha_angle,
        asr_factor=s.asr_factor,
    )
    goal = services.quran_goal(user, create=False)
    return {
        "settings": PrayerSettingsSerializer(s).data,
        "times": {k: getattr(t, k) for k in ("fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha")},
        "in_ramadan": s.in_ramadan(day),
        "quran": (
            {"goal_id": goal.id, "done": goal.current_value or 0, "total": goal.target_value}
            if goal
            else None
        ),
    }


class SpiritView(APIView):
    @extend_schema(responses={200: dict})
    def get(self, request: Request) -> Response:
        return Response(_spirit(request.user))

    @extend_schema(request=PrayerSettingsSerializer, responses={200: dict})
    def patch(self, request: Request) -> Response:
        from apps.prayers.services import replan_prayers

        s, _ = PrayerSettings.objects.get_or_create(user=request.user)
        ser = PrayerSettingsSerializer(s, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        changed = any(getattr(s, k) != v for k, v in ser.validated_data.items())
        ser.save()
        if changed:  # an unchanged save must not wipe manual edits of future prayers
            replan_prayers(request.user)
        return Response(_spirit(request.user))


class QuranView(APIView):
    @extend_schema(request=QuranWrite, responses={200: dict})
    @idempotent
    def post(self, request: Request) -> Response:
        services.quran_add(request.user, _input(QuranWrite, request)["pages"])
        return Response(_spirit(request.user)["quran"])


class PrepDoneView(APIView):
    """Mark one preparation block done (or back to planned)."""

    @extend_schema(request=None, responses={200: dict})
    def post(self, request: Request, pk: str) -> Response:
        from apps.schedule.models import Event
        from apps.schedule.services import event_set_status

        event = _get(Event, request.user, pk)
        if not event.title.startswith(f"{services.PREP} · ") or event.deleted_at:
            raise NotFoundError()
        if event.status == "CANCELLED":
            raise serializers.ValidationError({"status": ["The block is cancelled."]})
        new = "PLANNED" if event.status == "DONE" else "DONE"
        event_set_status(user=request.user, event=event, status=new)
        return Response({"id": event.id, "status": new})
