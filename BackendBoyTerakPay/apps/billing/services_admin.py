"""
Admin tomonidan shartnoma hisoblash sozlamalari: tarif o'zgarishi va pauza.

UMUMIY QOIDA — o'tmish o'zgarmaydi. Allaqachon hisoblangan kunlar
(`DailyCharge` — o'z stavkasining nusxasini saqlaydi) tegilmaydi; har ikkala
amal faqat OXIRGI HISOBLANGAN KUNDAN KEYINGI kunlarga ta'sir qiladi. Aks
holda stavka jadvali va hisoblanmalardagi nusxa bir-biriga zid bo'lib
qolardi va solishtirish bu farqni abadiy «xato» deb ko'rsatardi.

Tarif o'zgarishi YANGI davr qo'shish orqali bo'ladi (shartnomani
tahrirlash emas). Stavka jadvalida teshik bo'lsa billing `RateNotFound`
bilan to'xtaydi, shuning uchun:
  * jadval bo'sh bo'lsa — bazaviy stavka [boshlanish, X−1] davriga yoziladi,
    so'ng yangi stavka [X, ∞) — tarix uzluksiz qoladi;
  * ochiq davr bo'lsa — u X−1 da yopiladi va yangisi X dan boshlanadi.
"""

from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.billing.models import ContractBillingPause, RentalRate
from apps.billing.services import create_rate_period
from apps.contracts.models import ContractStatus, RentalContract
from apps.contracts.services import last_billed_date
from core.dates import business_today
from core.exceptions import ConflictError, NotFoundError, ValidationError


def _first_changeable_day(contract: RentalContract) -> date:
    """O'zgartirish mumkin bo'lgan eng erta kun: oxirgi hisoblangan kundan keyingi."""
    billed = last_billed_date(contract)
    return max(contract.start_date, billed + timedelta(days=1)) if billed else contract.start_date


def _require_active(contract: RentalContract) -> None:
    if contract.status != ContractStatus.ACTIVE:
        raise ConflictError("Faqat amaldagi shartnomada o'zgartirish mumkin.")


@transaction.atomic
def change_rate(
    *, contract: RentalContract, amount_tiyin: int, valid_from: date, reason: str, actor
) -> RentalRate:
    """`valid_from` dan boshlab yangi kunlik tarif (muddatsiz)."""
    _require_active(contract)
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Sabab majburiy (kamida 3 belgi).")
    if not isinstance(amount_tiyin, int) or amount_tiyin <= 0:
        raise ValidationError("Tarif musbat butun son (tiyin) bo'lishi kerak.")
    earliest = _first_changeable_day(contract)
    if valid_from < earliest:
        raise ValidationError(
            f"Tarif {earliest} dan oldin o'zgartirilmaydi — undan oldingi kunlar allaqachon hisoblangan."
        )

    periods = list(RentalRate.objects.select_for_update().filter(contract=contract).order_by("valid_from"))
    if not periods:
        # Bazaviy stavka tarixini saqlab qolamiz — aks holda boshlanishdan
        # X gacha bo'lgan kunlar jadvalda teshik bo'lib qolardi.
        if valid_from > contract.start_date:
            create_rate_period(
                contract=contract,
                amount_tiyin=contract.daily_rate,
                valid_from=contract.start_date,
                valid_to=valid_from - timedelta(days=1),
                actor=actor,
                reason="Bazaviy stavka (tarif o'zgarishidan oldingi davr)",
            )
    else:
        open_period = next((p for p in periods if p.valid_to is None), None)
        if any(p.valid_from >= valid_from for p in periods):
            raise ConflictError("Bu sanadan keyin allaqachon stavka davri bor. Avval uni ko'rib chiqing.")
        if open_period is not None:
            before = {"valid_to": None}
            open_period.valid_to = valid_from - timedelta(days=1)
            open_period.save(update_fields=["valid_to", "updated_at"])
            audit.record(
                AuditAction.RENTAL_RATE_CLOSED,
                actor=actor,
                entity_type="RentalRate",
                entity_id=open_period.id,
                before=before,
                after={"valid_to": str(open_period.valid_to)},
                metadata={"contract_id": contract.id, "reason": reason[:200]},
            )
        else:
            last = periods[-1]
            if last.valid_to and last.valid_to + timedelta(days=1) != valid_from:
                raise ConflictError(
                    f"Stavka jadvali {last.valid_to} da tugaydi — yangi davr {last.valid_to + timedelta(days=1)} dan boshlanishi kerak."
                )

    return create_rate_period(
        contract=contract, amount_tiyin=amount_tiyin, valid_from=valid_from, actor=actor, reason=reason
    )


def _overlaps(contract: RentalContract, start: date, end: date | None, *, exclude_id=None) -> bool:
    queryset = ContractBillingPause.objects.filter(contract=contract)
    if exclude_id:
        queryset = queryset.exclude(pk=exclude_id)
    for pause in queryset:
        pause_end = pause.end_date or date.max
        new_end = end or date.max
        if pause.start_date <= new_end and start <= pause_end:
            return True
    return False


@transaction.atomic
def pause_billing(
    *, contract: RentalContract, start_date: date, end_date: date | None, reason: str, actor
) -> ContractBillingPause:
    """Hisoblashni vaqtincha to'xtatish (shartnoma ACTIVE bo'lib qoladi)."""
    _require_active(contract)
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Sabab majburiy (kamida 3 belgi).")
    earliest = _first_changeable_day(contract)
    if start_date < earliest:
        raise ValidationError(
            f"Pauza {earliest} dan oldin boshlanmaydi — oldingi kunlar hisoblangan. "
            "Hisoblangan kunni kechirish uchun hisoblanmani «ozod qilish» dan foydalaning."
        )
    if end_date is not None and end_date < start_date:
        raise ValidationError("Tugash sanasi boshlanishdan oldin bo'lolmaydi.")
    if _overlaps(contract, start_date, end_date):
        raise ConflictError("Bu davr mavjud pauza bilan kesishadi.")

    pause = ContractBillingPause.objects.create(
        contract=contract, start_date=start_date, end_date=end_date,
        reason=reason[:200], created_by=actor,
    )
    audit.record(
        AuditAction.BILLING_PAUSE_CREATED,
        actor=actor,
        entity_type="RentalContract",
        entity_id=contract.id,
        after={"start_date": str(start_date), "end_date": str(end_date) if end_date else None},
        metadata={"reason": reason[:200], "pause_id": pause.id},
    )
    return pause


@transaction.atomic
def end_pause(*, contract: RentalContract, pause_id: int, end_date: date, actor) -> ContractBillingPause:
    """
    Pauzani yakunlaydi — `end_date` dan KEYINGI kundan hisoblash qayta boshlanadi.

    O'tmishga yopib bo'lmaydi: pauza davridagi kunlar hisoblanmagan va
    scheduler ularni orqaga qaytib yaratmaydi — ular «yo'qolgan hisoblanma»
    bo'lib qolardi. Shuning uchun eng erta tugash — kecha.
    """
    pause = ContractBillingPause.objects.select_for_update().filter(pk=pause_id, contract=contract).first()
    if pause is None:
        raise NotFoundError("Pauza topilmadi.")
    if pause.end_date is not None and pause.end_date < business_today():
        raise ConflictError("Bu pauza allaqachon tugagan.")
    earliest = max(pause.start_date, business_today() - timedelta(days=1))
    if end_date < earliest:
        raise ValidationError(f"Pauza {earliest} dan oldin yakunlanmaydi.")
    if _overlaps(contract, pause.start_date, end_date, exclude_id=pause.id):
        raise ConflictError("Yangi tugash sanasi boshqa pauza bilan kesishadi.")

    before = {"end_date": str(pause.end_date) if pause.end_date else None}
    pause.end_date = end_date
    pause.save(update_fields=["end_date", "updated_at"])
    audit.record(
        AuditAction.BILLING_PAUSE_ENDED,
        actor=actor,
        entity_type="RentalContract",
        entity_id=contract.id,
        before=before,
        after={"end_date": str(end_date)},
        metadata={"pause_id": pause.id},
    )
    return pause
