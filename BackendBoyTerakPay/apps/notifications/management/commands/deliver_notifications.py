import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.notifications.delivery import process_batch


class Command(BaseCommand):
    help = "Telegram notification outbox navbatini xavfsiz yetkazadi."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Bitta batchdan so'ng chiqish")
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument("--poll-seconds", type=float, default=5.0)

    def handle(self, *args, **options):
        if not settings.NOTIFICATIONS_TELEGRAM_ENABLED:
            raise CommandError("NOTIFICATIONS_TELEGRAM_ENABLED yoqilmagan.")
        if not str(settings.TELEGRAM_BOT_TOKEN).strip():
            raise CommandError("TELEGRAM_BOT_TOKEN sozlanmagan.")
        while True:
            totals = process_batch(limit=options["limit"])
            if totals:
                self.stdout.write(" ".join(f"{key}={value}" for key, value in sorted(totals.items())))
            if options["once"]:
                return
            time.sleep(max(0.25, min(options["poll_seconds"], 60.0)))
