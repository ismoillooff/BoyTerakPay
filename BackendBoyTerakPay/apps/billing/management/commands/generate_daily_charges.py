"""
Kunlik hisoblanmalarni yaratish.

    manage.py generate_daily_charges
    manage.py generate_daily_charges --date=2026-08-31
    manage.py generate_daily_charges --from-date=2026-08-01 --to-date=2026-08-31
    manage.py generate_daily_charges --dry-run

Idempotent: xohlagancha marta ishga tushirish mumkin. Kafolat DB darajasida —
`uq_daily_charge_contract_date_active` yagona indeksi (28-talab).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from apps.billing import services
from apps.billing.models import BillingRun
from core.dates import business_today, date_range


class Command(BaseCommand):
    help = "Faol shartnomalar uchun kunlik ijara hisoblanmalarini yaratadi."

    def add_arguments(self, parser):
        parser.add_argument(
            "--date",
            help="Aniq sana (YYYY-MM-DD). Ko'rsatilmasa — bugungi biznes kuni.",
        )
        parser.add_argument("--from-date", help="Backfill boshlanishi (YYYY-MM-DD)")
        parser.add_argument("--to-date", help="Backfill tugashi (YYYY-MM-DD)")
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Hech narsa yozmasdan, qancha hisoblanma yaratilishini ko'rsatadi.",
        )
        parser.add_argument(
            "--market-id", type=int, action="append",
            help="Faqat shu bozor(lar) uchun. Bir necha marta berilishi mumkin.",
        )
        parser.add_argument(
            "--no-lock", action="store_true",
            help="Maslahat qulfini o'tkazib yuborish (test uchun).",
        )

    def handle(self, *args, **options):
        dates = self._resolve_dates(options)
        dry_run = options["dry_run"]
        market_ids = options.get("market_id")
        batch_id = uuid.uuid4()

        command_args = {
            "date": options.get("date"),
            "from_date": options.get("from_date"),
            "to_date": options.get("to_date"),
            "dry_run": dry_run,
            "market_ids": market_ids,
        }

        if dry_run:
            self.stdout.write(self.style.WARNING(
                "DRY-RUN: bazaga hech narsa yozilmaydi."
            ))

        lock_key = f"generate:{dates[0]}:{dates[-1]}"
        lock = services.RunLock(lock_key)
        if options["no_lock"] or dry_run:
            self._run_all(dates, dry_run, market_ids, batch_id, command_args)
            return

        with lock:
            if not lock.acquired:
                raise CommandError(
                    "Boshqa hisoblash jarayoni ishlamoqda. "
                    "Dublikat DB indeksi bilan baribir bloklanadi, lekin "
                    "behuda ishni oldini olish uchun to'xtatildi."
                )
            self._run_all(dates, dry_run, market_ids, batch_id, command_args)

    # ------------------------------------------------------------------
    def _run_all(self, dates, dry_run, market_ids, batch_id, command_args):
        totals = {"scanned": 0, "created": 0, "skipped": 0, "errors": 0}

        for day in dates:
            run = None
            try:
                result = services.generate_charges_for_date(
                    day,
                    dry_run=dry_run,
                    market_ids=market_ids,
                    batch_id=batch_id,
                    command_args=command_args,
                )
            except Exception as exc:  # noqa: BLE001
                # Kutilmagan xato: yugurish FAILED deb belgilanadi, keyingi
                # kunlar davom etadi — bitta kun butun backfill'ni to'xtatmasin.
                run = BillingRun.objects.filter(
                    batch_id=batch_id, billing_date=day
                ).first()
                if run is not None:
                    services.mark_run_failed(run, exc)
                self.stderr.write(self.style.ERROR(f"{day}: XATO — {exc}"))
                totals["errors"] += 1
                continue

            totals["scanned"] += result.contracts_scanned
            totals["created"] += result.charges_created
            totals["skipped"] += result.charges_skipped
            totals["errors"] += len(result.errors)
            self._print_day(day, result)

        self.stdout.write("")
        style = self.style.ERROR if totals["errors"] else self.style.SUCCESS
        self.stdout.write(style(
            f"JAMI: {len(dates)} kun · skanerlandi {totals['scanned']} · "
            f"yaratildi {totals['created']} · o'tkazildi {totals['skipped']} · "
            f"xato {totals['errors']}"
        ))

    def _print_day(self, day, result):
        skips = ", ".join(f"{k}={v}" for k, v in sorted(result.skip_breakdown.items()))
        line = (
            f"{day}  skanerlandi={result.contracts_scanned:<4} "
            f"yaratildi={result.charges_created:<4} "
            f"o'tkazildi={result.charges_skipped:<4}"
        )
        if skips:
            line += f"  [{skips}]"
        self.stdout.write(line)
        for error in result.errors[:10]:
            self.stderr.write(self.style.ERROR(
                f"    shartnoma {error['contract_id']}: "
                f"{error['code']} — {error['message']}"
            ))
        if len(result.errors) > 10:
            self.stderr.write(f"    … va yana {len(result.errors) - 10} ta xato")

    def _resolve_dates(self, options) -> list:
        single = options.get("date")
        start = options.get("from_date")
        end = options.get("to_date")

        if single and (start or end):
            raise CommandError("--date ni --from-date/--to-date bilan birga bermang.")
        if bool(start) != bool(end):
            raise CommandError("--from-date va --to-date birga berilishi kerak.")

        if start:
            first, last = self._parse(start), self._parse(end)
            if last < first:
                raise CommandError("--to-date, --from-date dan oldin bo'lolmaydi.")
            days = list(date_range(first, last))
            if len(days) > 366:
                raise CommandError(
                    f"Oraliq juda katta ({len(days)} kun). Maksimal 366 kun — "
                    "backfill'ni bo'lib bajaring."
                )
            return days

        return [self._parse(single) if single else business_today()]

    @staticmethod
    def _parse(value: str):
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError as exc:
            raise CommandError(f"Sana formati noto'g'ri: {value!r}. YYYY-MM-DD kutiladi.") from exc
