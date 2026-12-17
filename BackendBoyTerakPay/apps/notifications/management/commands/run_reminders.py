from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from apps.notifications.reminders import run_all
from core.dates import business_today


class Command(BaseCommand):
    help = "Kunlik idempotent seller/collector/cashier/finance eslatmalarini yaratadi."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Asia/Tashkent biznes sanasi (YYYY-MM-DD)")

    def handle(self, *args, **options):
        try:
            day = datetime.strptime(options["date"], "%Y-%m-%d").date() if options["date"] else business_today()
        except ValueError as exc:
            raise CommandError("--date YYYY-MM-DD formatida bo'lishi kerak.") from exc
        totals = run_all(day=day)
        self.stdout.write(" ".join(f"{key}={value}" for key, value in totals.items()))
