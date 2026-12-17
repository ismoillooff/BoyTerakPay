"""
To'lovni qarzlarga taqsimlash — FIFO.

QOIDA: eng ESKI ochiq hisoblanma birinchi yopiladi. Sabab operatsion, texnik
emas — qarzdorlik yoshi (necha kun qarzdor) pattachi va admin uchun asosiy
ko'rsatkich. Agar to'lov ixtiyoriy kunga tushsa, «3 kun qarzdor» degan raqam
ma'nosini yo'qotardi.

Ortiqcha summa YO'QOLMAYDI — u avans jurnaliga (CreditEntry) tushadi va
keyingi kunlarda avtomatik ishlatiladi (F-1).

Bu modul FAQAT tasdiqlangan (CONFIRMED) to'lovlar bilan ishlaydi. Kutilayotgan
to'lov hech qanday qarzni kamaytirmaydi (F-9, F-10).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Sum

from apps.billing import services as billing_services
from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.payments.constants import CreditEntryKind, PaymentStatus
from apps.payments.models import CreditEntry, Payment, PaymentAllocation


@dataclass
class AllocationResult:
    """Bitta taqsimlash amalining natijasi. Barcha summalar TIYINda."""

    payment_id: int
    allocated_tiyin: int = 0
    credit_tiyin: int = 0
    charges_closed: int = 0
    charges_touched: list[int] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "payment_id": self.payment_id,
            "allocated_tiyin": self.allocated_tiyin,
            "credit_tiyin": self.credit_tiyin,
            "charges_closed": self.charges_closed,
            "charges_touched": self.charges_touched,
        }


# ---------------------------------------------------------------- o'qish
def paid_amounts(charge_ids) -> dict[int, int]:
    """
    {daily_charge_id: to'langan_tiyin}.

    FAQAT CONFIRMED to'lovlar hisoblanadi. Bekor qilingan (REVERSED) to'lovning
    taqsimotlari bazada QOLADI (F-3 — moliyaviy yozuv o'chirilmaydi), lekin
    bu yerda sanalmaydi. Shu sabab bekor qilish avtomatik ravishda qarzni
    qaytaradi va qo'lda tuzatish talab qilmaydi.
    """
    charge_ids = list(charge_ids)
    if not charge_ids:
        return {}
    rows = (
        PaymentAllocation.objects.filter(
            daily_charge_id__in=charge_ids,
            payment__status=PaymentStatus.CONFIRMED,
        )
        .values("daily_charge_id")
        .annotate(total=Sum("amount_tiyin"))
    )
    return {row["daily_charge_id"]: row["total"] or 0 for row in rows}


def paid_amount_for(charge_id: int) -> int:
    return paid_amounts([charge_id]).get(charge_id, 0)


def available_credit(tenant_id: int) -> int:
    """Ijarachining ishlatilmagan avansi — jurnal yig'indisi (saldo maydoni yo'q)."""
    total = CreditEntry.objects.filter(tenant_id=tenant_id).aggregate(
        total=Sum("amount_tiyin")
    )["total"]
    return max(total or 0, 0)


class PaymentAllocationSource:
    """
    `settings.BILLING_ALLOCATION_SOURCE` uchun amalga oshirish.

    Billing moduli to'lovlar haqida hech narsa bilmaydi — u faqat shu
    interfeys orqali «qancha to'langan?» deb so'raydi (apps/billing/allocations.py).
    """

    def paid_amounts(self, charge_ids) -> dict[int, int]:
        return paid_amounts(charge_ids)

    def available_credit(self, tenant_id: int) -> int:
        return available_credit(tenant_id)


# ---------------------------------------------------------------- yozish
@transaction.atomic
def allocate_payment(payment: Payment, *, actor=None) -> AllocationResult:
    """
    Tasdiqlangan to'lovni ochiq hisoblanmalarga FIFO taqsimlaydi.

    Idempotent: allaqachon taqsimlangan summa hisobga olinadi, shuning uchun
    ikki marta chaqirilsa ikkinchi marta pul «paydo bo'lmaydi».

    Tranzaksiya IMMEDIATE rejimda ochiladi (settings), ya'ni ikkita parallel
    to'lov bir hisoblanmani ikki marta yopa olmaydi.
    """
    if payment.status != PaymentStatus.CONFIRMED:
        raise ValueError(
            "Taqsimlash faqat tasdiqlangan to'lov uchun bajariladi — "
            f"joriy holat {payment.status}."
        )

    result = AllocationResult(payment_id=payment.id)

    already = (
        payment.allocations.aggregate(total=Sum("amount_tiyin"))["total"] or 0
    )
    credited = (
        CreditEntry.objects.filter(
            payment=payment, kind=CreditEntryKind.OVERPAYMENT
        ).aggregate(total=Sum("amount_tiyin"))["total"]
        or 0
    )
    remaining = payment.amount_tiyin - already - credited
    if remaining <= 0:
        return result

    remaining = _consume(
        tenant_id=payment.tenant_id,
        payment=payment,
        remaining=remaining,
        result=result,
    )

    if remaining > 0:
        # Ortiqcha — avans jurnaliga. Pul yo'qolmaydi (F-1).
        CreditEntry.objects.create(
            tenant_id=payment.tenant_id,
            kind=CreditEntryKind.OVERPAYMENT,
            amount_tiyin=remaining,
            payment=payment,
            note="To'lovning taqsimlanmagan qismi",
            created_by=actor,
        )
        result.credit_tiyin = remaining

    return result


@transaction.atomic
def apply_available_credit(tenant_id: int, *, actor=None) -> AllocationResult | None:
    """
    Mavjud avansni ochiq hisoblanmalarga qo'llaydi.

    Yangi kunlik hisoblanma yaratilgandan keyin chaqiriladi: avansi bor
    ijarachi ertalab qarzdor bo'lib turmasligi kerak.

    Taqsimot yozuvi avansni HOSIL QILGAN to'lovga bog'lanadi — shunda
    «qaysi to'lov qaysi kunni yopdi?» savoli javobsiz qolmaydi va
    Σ(allocation) ≤ payment.amount invarianti saqlanadi.
    """
    balance = available_credit(tenant_id)
    if balance <= 0:
        return None

    # Avans manbalari — eng eskisidan boshlab.
    sources = list(
        CreditEntry.objects.filter(
            tenant_id=tenant_id, kind=CreditEntryKind.OVERPAYMENT
        )
        .select_related("payment")
        .order_by("created_at", "id")
    )

    aggregate = AllocationResult(payment_id=0)
    for source in sources:
        if balance <= 0:
            break
        payment = source.payment
        if payment is None or payment.status != PaymentStatus.CONFIRMED:
            continue

        unallocated = payment.amount_tiyin - (
            payment.allocations.aggregate(total=Sum("amount_tiyin"))["total"] or 0
        )
        usable = min(unallocated, balance)
        if usable <= 0:
            continue

        result = AllocationResult(payment_id=payment.id)
        left = _consume(
            tenant_id=tenant_id, payment=payment, remaining=usable, result=result
        )
        used = usable - left
        if used <= 0:
            continue

        CreditEntry.objects.create(
            tenant_id=tenant_id,
            kind=CreditEntryKind.APPLIED,
            amount_tiyin=-used,
            payment=payment,
            note="Avans qarzga qo'llanildi",
            created_by=actor,
        )
        balance -= used
        aggregate.allocated_tiyin += result.allocated_tiyin
        aggregate.charges_closed += result.charges_closed
        aggregate.charges_touched.extend(result.charges_touched)

    return aggregate if aggregate.allocated_tiyin else None


def _consume(*, tenant_id: int, payment: Payment, remaining: int,
             result: AllocationResult) -> int:
    """
    `remaining` summani ochiq hisoblanmalarga eng eskisidan boshlab tarqatadi.

    Qaytaradi: sarflanmagan qoldiq.
    """
    charges = list(
        DailyCharge.objects.filter(
            tenant_id=tenant_id, status__in=DailyChargeStatus.open_statuses()
        ).order_by("billing_date", "id")
    )
    if not charges:
        return remaining

    paid_map = paid_amounts([c.id for c in charges])

    for charge in charges:
        if remaining <= 0:
            break
        due = charge.payable_amount_tiyin - paid_map.get(charge.id, 0)
        if due <= 0:
            # Holat va taqsimot mos emas — holatni tiklaymiz, pul sarflamaymiz.
            _sync_status(charge, paid_map.get(charge.id, 0))
            continue

        take = min(due, remaining)
        allocation, created = PaymentAllocation.objects.get_or_create(
            payment=payment,
            daily_charge=charge,
            defaults={
                "amount_tiyin": take,
                "billing_date_snapshot": charge.billing_date,
            },
        )
        if not created:
            # Bu to'lov bu kunni allaqachon qisman yopgan — qo'shib qo'yamiz.
            allocation.amount_tiyin += take
            allocation.save(update_fields=["amount_tiyin", "updated_at"])

        remaining -= take
        new_paid = paid_map.get(charge.id, 0) + take
        paid_map[charge.id] = new_paid
        _sync_status(charge, new_paid)

        result.allocated_tiyin += take
        result.charges_touched.append(charge.id)
        if charge.status == DailyChargeStatus.PAID:
            result.charges_closed += 1

    return remaining


def _sync_status(charge: DailyCharge, paid_tiyin: int) -> None:
    """Hisoblanma holatini to'langan summadan HOSIL QILADI (billing yagona manbai)."""
    new_status = billing_services.recalculate_status(charge, paid_tiyin)
    if new_status != charge.status:
        charge.status = new_status
        charge.save(update_fields=["status", "updated_at"])


@transaction.atomic
def unwind_allocations(payment: Payment, *, actor=None) -> int:
    """
    To'lov bekor qilinganda hisoblanma holatlarini qaytaradi.

    Taqsimot QATORLARI O'CHIRILMAYDI (F-3) — ular bekor qilingan to'lovga
    bog'liq bo'lib qoladi va `paid_amounts()` ularni sanamaydi. Bu yerda
    faqat hisoblanmalarning HOSILA holati qayta hisoblanadi va bu to'lovdan
    kelib chiqqan ishlatilmagan avans teskari yoziladi.
    """
    charge_ids = list(payment.allocations.values_list("daily_charge_id", flat=True))
    paid_map = paid_amounts(charge_ids)
    touched = 0
    for charge in DailyCharge.objects.filter(id__in=charge_ids):
        new_status = billing_services.recalculate_status(
            charge, paid_map.get(charge.id, 0)
        )
        if new_status != charge.status:
            charge.status = new_status
            charge.save(update_fields=["status", "updated_at"])
            touched += 1

    credit_left = (
        CreditEntry.objects.filter(payment=payment).aggregate(
            total=Sum("amount_tiyin")
        )["total"]
        or 0
    )
    if credit_left > 0:
        CreditEntry.objects.create(
            tenant_id=payment.tenant_id,
            kind=CreditEntryKind.REVERSAL,
            amount_tiyin=-credit_left,
            payment=payment,
            note="To'lov bekor qilindi — avans qaytarildi",
            created_by=actor,
        )
    return touched
