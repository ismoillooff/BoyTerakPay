"""
Kutilayotgan naqd e'lonlarini hozirgi mas'ul pattachiga o'tkazish.

Joy/sektor pattachisi o'zgarganda buni servislar o'zi qiladi; bu buyruq
avvaldan osilib qolganlar uchun (bir martalik tuzatish yoki tekshiruv).

  manage.py reroute_cash_declarations --dry-run
  manage.py reroute_cash_declarations --place A-001
"""

from django.core.management.base import BaseCommand

from apps.cash.routing import reroute_open_declarations
from apps.shops.models import MarketPlace


class Command(BaseCommand):
    help = "Kutilayotgan naqd e'lonlarini joyning hozirgi mas'ul pattachisiga o'tkazadi."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Faqat ko'rsatadi, o'zgartirmaydi")
        parser.add_argument("--place", action="append", default=[], help="Savdo joyi kodi (bir necha marta)")

    def handle(self, *args, **options):
        places = MarketPlace.objects.filter(code__in=options["place"]) if options["place"] else None
        result = reroute_open_declarations(
            places=places, actor=None, reason="osilib qolgan e'lonlarni tuzatish", dry_run=options["dry_run"],
        )
        mode = "DRY-RUN" if options["dry_run"] else "APPLIED"
        self.stdout.write(
            f"{mode} moved={result['moved']} unchanged={result['unchanged']} orphan={result['orphan']} "
            f"by_collector={result['by_collector']}"
        )
