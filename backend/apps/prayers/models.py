"""Where and how the user prays: drives the daily prayer events in the schedule."""

from __future__ import annotations

from datetime import time

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class PrayerSettings(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.CASCADE, related_name="prayer_settings"
    )
    enabled = models.BooleanField(default=True)
    city = models.CharField(max_length=80, default="Бишкек")
    latitude = models.FloatField(default=42.8746, validators=[MinValueValidator(-66), MaxValueValidator(66)])
    longitude = models.FloatField(
        default=74.5698, validators=[MinValueValidator(-180), MaxValueValidator(180)]
    )
    # Muslim World League angles; Asr shadow factor 2 = Hanafi
    fajr_angle = models.FloatField(default=18.0)
    isha_angle = models.FloatField(default=17.0)
    asr_factor = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1), MaxValueValidator(2)]
    )
    juma = models.BooleanField(default=True)
    juma_start = models.TimeField(default=time(12, 45))
    juma_minutes = models.PositiveSmallIntegerField(default=60)
    reminder_minutes = models.PositiveSmallIntegerField(default=5)
    azkar = models.BooleanField(default=True)  # morning azkar after Fajr, evening after Asr
    ramadan_start = models.DateField(null=True, blank=True)
    ramadan_end = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "prayer_settings"

    def __str__(self) -> str:
        return f"prayers of {self.user_id} in {self.city}"

    def in_ramadan(self, day) -> bool:
        return bool(self.ramadan_start and self.ramadan_end and self.ramadan_start <= day <= self.ramadan_end)
