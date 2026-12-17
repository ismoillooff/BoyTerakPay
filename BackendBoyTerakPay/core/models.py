"""Umumiy abstrakt modellar."""

from __future__ import annotations

import uuid

from django.db import models


class TimeStampedModel(models.Model):
    """Yaratilish va o'zgarish vaqtini kuzatuvchi baza."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PublicIDModel(models.Model):
    """
    Tashqi dunyoga ko'rsatiladigan barqaror identifikator.

    Ketma-ket butun son ID'lar API'da oshkor qilinmaydi: ular obyektlar sonini
    fosh qiladi va sanab chiqishga (enumeration) imkon beradi.
    """

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        abstract = True


class BaseModel(TimeStampedModel, PublicIDModel):
    class Meta:
        abstract = True
