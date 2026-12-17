"""Maxsus model maydonlari."""

from django.db import models


class MoneyField(models.BigIntegerField):
    """
    Pul miqdori — TIYINda saqlanadigan butun son (1 UZS = 100 tiyin).

    DecimalField ataylab ishlatilmaydi: SQLite'da haqiqiy NUMERIC turi yo'q,
    shuning uchun DB darajasidagi CHECK va taqqoslashlar ishonchsiz bo'lardi.
    core.money moduliga qarang.
    """

    description = "Pul miqdori (tiyin)"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("help_text", "Tiyinda (1 UZS = 100 tiyin)")
        super().__init__(*args, **kwargs)
