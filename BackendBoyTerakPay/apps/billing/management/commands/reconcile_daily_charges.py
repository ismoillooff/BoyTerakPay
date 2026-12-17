"""
Hisoblanmalarni solishtirish (reconciliation).

    manage.py reconcile_daily_charges
    manage.py reconcile_daily_charges --date=2026-08-31
    manage.py reconcile_daily_charges --from-date=2026-08-01 --to-date=2026-08-31

MUHIM: bu buyruq HECH NARSANI TUZATMAYDI. U faqat hisobot beradi.

Sabab: moliyaviy anomaliyani avtomatik «tuzatish» — bu ma'lumotni ko'r-ko'rona
o'zgartirish demak. Yo'qolgan hisoblanma sababi scheduler ishlamagani ham,
shartnoma noto'g'ri kiritilgani ham bo'lishi mumkin; ikkalasi ham TURLI
harakat talab qiladi. Tuzatish har doim odam qaroridan keyin, aniq buyruq
bilan bajariladi (generate_daily_charges --date=...).
"""

from __future__ import annotations

from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.billing import selectors
from core.dates import business_today, date_range


class Command(BaseCommand):
    help = "Kunlik hisoblanmalardagi anomaliyalarni aniqlaydi (tuzatmaydi)."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Aniq sana (YYYY-MM-DD)")
        parser.add_argument("--from-date")
        parser.add_argument("--to-date")
        parser.add_argument("--market-id", type=int)
        parser.add_argument(
            "--fail-on-anomaly",
            action="store_true",
            help="Anomaliya topilsa nolga teng bo'lmagan kod bilan chiqadi (CI/monitoring uchun).",
        )

    def handle(self, *args, **options):
        dates = self._resolve_dates(options)
        market_id = options.get("market_id")
        total_anomalies = 0

        for day in dates:
            missing = selectors.find_missing_charges(day, market_id=market_id)
            duplicates = selectors.find_duplicate_anomalies(day)
            invalid_rates = selectors.find_invalid_rate_snapshots(day)

            count = len(missing) + len(duplicates) + len(invalid_rates)
            total_anomalies += count

            if count == 0:
                self.stdout.write(self.style.SUCCESS(f"{day}  ✓ anomaliya yo'q"))
                continue

            self.stdout.write(self.style.ERROR(f"{day}  ✗ {count} ta anomaliya"))

            if missing:
                self.stdout.write(f"  YO'QOLGAN HISOBLANMALAR ({len(missing)}):")
                for item in missing[:20]:
                    self.stdout.write(
                        f"    {item.market_place_code:<10} {item.tenant_name} "
                        f"(shartnoma {item.contract_id})"
                    )
                if len(missing) > 20:
                    self.stdout.write(f"    … va yana {len(missing) - 20} ta")
                self.stdout.write(self.style.WARNING(
                    f"    TUZATISH: manage.py generate_daily_charges --date={day}"
                ))

            if duplicates:
                self.stdout.write(f"  DUBLIKATLAR ({len(duplicates)}):")
                for item in duplicates:
                    self.stdout.write(
                        f"    shartnoma {item['contract_id']}: {item['count']} ta yozuv"
                    )
                self.stdout.write(self.style.WARNING(
                    "    Bu DB yagona indeksi bilan bloklangan bo'lishi kerak edi — "
                    "qo'lda tekshiring."
                ))

            if invalid_rates:
                self.stdout.write(f"  NOTO'G'RI SUMMALAR ({len(invalid_rates)}):")
                for item in invalid_rates[:20]:
                    self.stdout.write(
                        f"    #{item['id']} {item['market_place_code_snapshot']}: "
                        f"stavka={item['rate_snapshot_tiyin']} "
                        f"payable={item['payable_amount_tiyin']}"
                    )

        # Holat anomaliyalari sanadan mustaqil
        unexpected = selectors.find_unexpected_statuses()
        if unexpected:
            total_anomalies += len(unexpected)
            self.stdout.write(self.style.ERROR(
                f"\nSABABSIZ HOLATLAR ({len(unexpected)}):"
            ))
            for item in unexpected[:20]:
                self.stdout.write(f"    #{item['id']} {item['status']} — sabab yo'q")

        audit.record(
            AuditAction.BILLING_RECONCILE_RUN,
            outcome=AuditOutcome.FAILURE if total_anomalies else AuditOutcome.SUCCESS,
            metadata={
                "dates": [str(d) for d in dates[:10]],
                "date_count": len(dates),
                "anomalies": total_anomalies,
            },
        )

        self.stdout.write("")
        if total_anomalies:
            self.stdout.write(self.style.ERROR(
                f"JAMI {total_anomalies} ta anomaliya. Avtomatik tuzatish "
                "BAJARILMADI — yuqoridagi tavsiyalarga qarang."
            ))
            if options["fail_on_anomaly"]:
                raise SystemExit(1)
        else:
            self.stdout.write(self.style.SUCCESS("Anomaliya topilmadi."))

    def _resolve_dates(self, options):
        single = options.get("date")
        start, end = options.get("from_date"), options.get("to_date")
        if bool(start) != bool(end):
            raise CommandError("--from-date va --to-date birga berilishi kerak.")
        if start:
            days = list(date_range(self._parse(start), self._parse(end)))
            if len(days) > 366:
                raise CommandError("Oraliq juda katta (maksimal 366 kun).")
            return days
        return [self._parse(single) if single else business_today()]

    @staticmethod
    def _parse(value: str):
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError as exc:
            raise CommandError(f"Sana formati noto'g'ri: {value!r}") from exc
