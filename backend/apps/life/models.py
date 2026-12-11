"""Personal life areas driven from Telegram: exams, money, sleep, people."""

from __future__ import annotations

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from common.models import OwnedModel


class Exam(OwnedModel):
    """An exam or a graded control; preparation blocks are planned up to its date."""

    subject = models.CharField(max_length=120)
    date = models.DateField()
    tickets_total = models.PositiveSmallIntegerField(default=0)  # 0 = not counted in tickets
    tickets_done = models.PositiveSmallIntegerField(default=0)
    prep_minutes = models.PositiveSmallIntegerField(default=90)  # per day while preparing
    prep_days = models.PositiveSmallIntegerField(default=7)  # how many days before to start

    class Meta:
        db_table = "life_exam"
        ordering = ["date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(tickets_total=0) | Q(tickets_done__lte=F("tickets_total")),
                name="life_exam_tickets_ck",
            )
        ]

    def __str__(self) -> str:
        return f"{self.subject} {self.date}"


class ExpenseCategory(models.TextChoices):
    FOOD = "FOOD", "🍽 Еда"
    TRANSPORT = "TRANSPORT", "🚕 Транспорт"
    STUDY = "STUDY", "📚 Учёба"
    HOME = "HOME", "🏠 Дом"
    HEALTH = "HEALTH", "💊 Здоровье"
    FUN = "FUN", "🎮 Отдых"
    GIFTS = "GIFTS", "🎁 Подарки и садака"
    TECH = "TECH", "💻 Техника и сервисы"
    OTHER = "OTHER", "📦 Другое"


class Expense(OwnedModel):
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    category = models.CharField(max_length=10, choices=ExpenseCategory.choices, default=ExpenseCategory.OTHER)
    note = models.CharField(max_length=200, default="", blank=True)
    spent_on = models.DateField()

    class Meta:
        db_table = "life_expense"
        ordering = ["-spent_on", "-created_at"]
        indexes = [models.Index(fields=["user", "spent_on"], name="life_expense_user_day_ix")]

    def __str__(self) -> str:
        return f"{self.amount} {self.category}"


class Budget(OwnedModel):
    monthly_limit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal(0))  # 0 = no limit
    currency = models.CharField(max_length=8, default="сом")

    class Meta:
        db_table = "life_budget"
        constraints = [models.UniqueConstraint(fields=["user"], name="life_budget_user_uq")]


class SleepRating(OwnedModel):
    """How the night before `date` felt: 1 bad, 2 fine, 3 great."""

    date = models.DateField()
    quality = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(3)])

    class Meta:
        db_table = "life_sleep"
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="life_sleep_day_uq")]


class Contact(OwnedModel):
    name = models.CharField(max_length=80)
    birthday = models.DateField(null=True, blank=True)  # the year is ignored for reminders
    every_days = models.PositiveSmallIntegerField(null=True, blank=True)  # nudge if silent this long
    last_contact = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "life_contact"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Income(OwnedModel):
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    note = models.CharField(max_length=200, default="", blank=True)
    received_on = models.DateField()

    class Meta:
        db_table = "life_income"
        ordering = ["-received_on", "-created_at"]
        indexes = [models.Index(fields=["user", "received_on"], name="life_income_user_day_ix")]


class CategoryLimit(OwnedModel):
    category = models.CharField(max_length=10, choices=ExpenseCategory.choices)
    monthly_limit = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "life_category_limit"
        constraints = [models.UniqueConstraint(fields=["user", "category"], name="life_cat_limit_uq")]
