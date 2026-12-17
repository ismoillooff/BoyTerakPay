"""
Bozor sotuvchilarini CSV'dan import qilish.

    python manage.py import_market_sellers import_data/boyterak_eko_sellers.csv --dry-run
    python manage.py import_market_sellers import_data/boyterak_eko_sellers.csv --apply

Dry-run va apply bir xil kod yo'lidan o'tadi (dry-run oxirida rollback).
Apply'da birorta xato bo'lsa — hech narsa saqlanmaydi. needs_review qatorlar
yaratilmaydi, faqat hisobotda ko'rsatiladi. Production'da apply'dan oldin
`python manage.py backup_database` majburiy.
"""

from datetime import date, timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.contracts.importer import run_import
from apps.markets.models import Organization
from core.dates import business_today


class Command(BaseCommand):
    help = "Bozor sotuvchilari, joylari, savdo turi va kunlik pattasini CSV'dan import qiladi."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--dry-run", action="store_true", help="Hech narsa saqlanmaydi, faqat hisobot.")
        mode.add_argument("--apply", action="store_true", help="Bazaga yozadi (avval backup!).")
        parser.add_argument(
            "--start-date",
            help="Shartnomalar boshlanish sanasi (YYYY-MM-DD). Sukut: ertangi biznes kuni — "
                 "import kuni uchun orqaga hisoblanma yaratilmasin.",
        )
        parser.add_argument(
            "--correct-unbilled-rates", action="store_true",
            help="Mavjud (import qilingan) shartnoma stavkasi fayldan farq qilsa — faqat hali boshlanmagan va "
                 "hisoblanmasi yo'q shartnomalarni audit bilan tuzatadi.",
        )
        parser.add_argument("--organization", type=int, help="Yangi bozor uchun tashkilot ID (bir nechta bo'lsa).")

    def handle(self, *args, **options):
        path = self._resolve(options["csv_path"])
        start = date.fromisoformat(options["start_date"]) if options["start_date"] else business_today() + timedelta(days=1)
        org = None
        if options["organization"]:
            org = Organization.objects.filter(pk=options["organization"]).first()
            if org is None:
                raise CommandError("Tashkilot topilmadi.")
        try:
            report = run_import(str(path), start_date=start, apply=options["apply"], organization=org,
                                correct_unbilled_rates=options["correct_unbilled_rates"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        mode = "APPLY" if options["apply"] else "DRY-RUN"
        out = self.stdout
        out.write(f"=== import_market_sellers [{mode}] {path.name} · shartnoma boshlanishi {start} ===")
        for key, value in report.counters().items():
            out.write(f"  {key:<20} {value}")
        out.write(f"  {'errors':<20} {len(report.errors)}")
        if report.review_rows:
            out.write("\n--- needs_review (yaratilmadi) ---")
            for line in report.review_rows:
                out.write(f"  {line}")
        if report.warnings:
            out.write("\n--- ogohlantirishlar ---")
            for line in report.warnings:
                out.write(f"  {line}")
        if report.errors:
            out.write("\n--- XATOLAR ---")
            for line in report.errors:
                out.write(self.style.ERROR(f"  {line}"))
            if options["apply"]:
                raise CommandError("Xatolar bor — hech narsa saqlanmadi (rollback).")
        if options["apply"]:
            out.write(self.style.SUCCESS("\nSaqlandi."))
        else:
            out.write(self.style.WARNING("\nDRY-RUN: hech narsa saqlanmadi."))

    @staticmethod
    def _resolve(raw: str) -> Path:
        path = Path(raw)
        if not path.exists():
            # `BackendBoyTerakPay/import_data/...` loyiha ildizidan berilgan bo'lsa ham ishlasin.
            alt = Path(__file__).resolve().parents[4] / Path(*path.parts[1:]) if len(path.parts) > 1 else path
            if alt.exists():
                return alt
            raise CommandError(f"Fayl topilmadi: {raw}")
        return path
