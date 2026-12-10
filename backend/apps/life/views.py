"""HTTP layer of the life areas: the same data and services the Telegram bot uses."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.life import services
from apps.life.models import Contact, Exam, Expense, ExpenseCategory, SleepRating
from apps.prayers.models import PrayerSettings
from common.exceptions import NotFoundError
from common.idempotency import idempotent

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


class ExpenseSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Expense
        fields = ["id", "amount", "category", "category_label", "note", "spent_on"]


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["id", "name", "birthday", "every_days", "last_contact"]


class ExamWrite(serializers.Serializer):
    subject = serializers.CharField(max_length=120)
    date = serializers.DateField()
    tickets_total = serializers.IntegerField(min_value=0, max_value=500, default=0)


class TicketsWrite(serializers.Serializer):
    tickets_done = serializers.IntegerField(min_value=0, max_value=500)


class ExpenseWrite(serializers.Serializer):
    amount = serializers.CharField(max_length=20)
    note = serializers.CharField(max_length=200, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=ExpenseCategory.choices, required=False)


class BudgetWrite(serializers.Serializer):
    monthly_limit = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal(0), max_value=Decimal("10000000")
    )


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
                "exams": ExamSerializer(Exam.objects.filter(user=user, date__gte=day), many=True).data,
                "money": {
                    "currency": b.currency,
                    "monthly_limit": b.monthly_limit,
                    "month_total": total,
                    "today_total": services.day_spent(user, day),
                    "by_category": [
                        {"category": c, "label": labels.get(c, c), "total": t} for c, t in by_cat
                    ],
                    "expenses": ExpenseSerializer(
                        Expense.objects.filter(user=user, spent_on__gte=day.replace(day=1)), many=True
                    ).data,
                },
                "sleep": list(
                    SleepRating.objects.filter(user=user, date__gt=day - timedelta(days=SLEEP_DAYS))
                    .order_by("date")
                    .values("date", "quality")
                ),
                "contacts": contacts,
            }
        )


class ExamListView(APIView):
    @extend_schema(request=ExamWrite, responses={201: dict})
    @idempotent
    def post(self, request: Request) -> Response:
        d = _input(ExamWrite, request)
        exam, blocks = services.exam_add(request.user, d["subject"], d["date"], d["tickets_total"])
        return Response({"exam": ExamSerializer(exam).data, "blocks": blocks}, status=status.HTTP_201_CREATED)


class ExamDetailView(APIView):
    @extend_schema(request=TicketsWrite, responses={200: ExamSerializer})
    def patch(self, request: Request, pk: str) -> Response:
        exam = _get(Exam, request.user, pk)
        done = _input(TicketsWrite, request)["tickets_done"]
        exam.tickets_done = min(done, exam.tickets_total) if exam.tickets_total else done
        exam.save(update_fields=["tickets_done", "updated_at"])
        return Response(ExamSerializer(exam).data)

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
    @extend_schema(responses={204: None})
    def delete(self, request: Request, pk: str) -> Response:
        _get(Expense, request.user, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BudgetView(APIView):
    @extend_schema(request=BudgetWrite, responses={200: dict})
    def put(self, request: Request) -> Response:
        b = services.budget(request.user)
        b.monthly_limit = _input(BudgetWrite, request)["monthly_limit"]
        b.save(update_fields=["monthly_limit", "updated_at"])
        return Response({"monthly_limit": b.monthly_limit, "currency": b.currency})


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

    @extend_schema(responses={200: ContactSerializer})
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
        ser.save()
        replan_prayers(request.user)
        return Response(_spirit(request.user))


class QuranView(APIView):
    @extend_schema(request=QuranWrite, responses={200: dict})
    def post(self, request: Request) -> Response:
        services.quran_add(request.user, _input(QuranWrite, request)["pages"])
        return Response(_spirit(request.user)["quran"])
