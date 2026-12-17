"""E2E dan keyin BAZA invariantlari (bot hisobotidan mustaqil dalil)."""
import django

django.setup()

from django.db.models import Sum  # noqa: E402

from apps.billing.debt import compute_debt  # noqa: E402
from apps.cash.models import CashDeclaration  # noqa: E402
from apps.cashbox.models import CashboxEntry, CashHandover  # noqa: E402
from apps.payments.models import Payment, PaymentAllocation  # noqa: E402
from apps.tenants.models import Tenant  # noqa: E402

tenant = Tenant.objects.get()
report = {
    "declarations": list(CashDeclaration.objects.values_list("status", "amount_tiyin")),
    "payments": list(Payment.objects.order_by("id").values_list("method", "status", "amount_tiyin", "source")),
    "allocations_sum": PaymentAllocation.objects.aggregate(s=Sum("amount_tiyin"))["s"],
    "handovers": list(CashHandover.objects.values_list("status", "amount_tiyin")),
    "cashbox_entries": list(CashboxEntry.objects.values_list("entry_type", "amount_tiyin")),
    "debt": compute_debt(tenant.id).as_dict(),
}
for key, value in report.items():
    print(f"{key}: {value}")

cash_payments = [p for p in report["payments"] if p[0] == "CASH"]
online = [p for p in report["payments"] if p[0] == "ONLINE"]
statuses = [d[0] for d in report["declarations"]]

# E'lonlar: bittasi tasdiqlangan (to'lov yaratdi), bittasi nizoli (pattachi
# «olmadim» dedi). ENG MUHIMI — nizoli e'lon HECH QANDAY pul yozuvi
# yaratmagan bo'lishi kerak; shuning uchun pastda CASH to'lov soni baribir
# bitta bo'lib qoladi.
assert statuses.count("COLLECTOR_CONFIRMED") == 1, report["declarations"]
assert statuses.count("DISPUTED") == 1, report["declarations"]
assert len(report["declarations"]) == 2, report["declarations"]
assert len(cash_payments) == 1 and cash_payments[0][1] == "CONFIRMED", (
    "nizoli e'lon to'lov yaratmasligi kerak"
)
assert len(online) == 1 and online[0][1] == "CONFIRMED"
assert len(report["handovers"]) == 1 and report["handovers"][0][0] == "CONFIRMED"
assert len(report["cashbox_entries"]) == 1, "CashboxEntry aynan bitta bo'lishi kerak"
assert report["cashbox_entries"][0][1] == cash_payments[0][2]
total_paid = sum(p[2] for p in report["payments"] if p[1] == "CONFIRMED")
assert report["allocations_sum"] <= total_paid
print("DB INVARIANTS: OK")
