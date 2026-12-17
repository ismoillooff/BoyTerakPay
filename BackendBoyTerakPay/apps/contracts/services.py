"""
Shartnoma hayot sikli (admin panel).

Moliyaviy tarixni himoya qilish qoidalari:
  * Shartnoma O'CHIRILMAYDI — faqat yakunlanadi (ENDED + end_date).
  * end_date allaqachon hisoblangan (bekor qilinmagan) kundan OLDIN bo'lolmaydi:
    aks holda chiqarilgan hisoblanmalar «shartnomasiz» qolardi. Avval ular
    tegishli ruxsat bilan bekor qilinishi kerak.
  * Stavkani admin paneldan o'zgartirish HALI YO'Q: Mini App tarifni
    `RentalContract.daily_rate` dan ko'rsatadi, stavka davri esa billingda
    ustun. O'zgartirish ochilsa sotuvchi boshqa tarifni ko'rardi
    (DocsBoyTerakPay/admin-panel-2.md → «Qolgan masalalar»).
"""

from __future__ import annotations

from datetime import date

from django.db import transaction
from django.db.models import Max

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.billing.constants import DailyChargeStatus
from apps.billing.models import DailyCharge
from apps.contracts.models import ContractStatus, RentalContract
from apps.shops.models import MarketPlaceStatus
from core.exceptions import ConflictError, ValidationError


def last_billed_date(contract: RentalContract) -> date | None:
    return (
        DailyCharge.objects.filter(contract=contract)
        .exclude(status=DailyChargeStatus.CANCELLED)
        .aggregate(d=Max("billing_date"))["d"]
    )


def allowed_end_date(contract: RentalContract) -> date | None:
    """
    Shartnomani yakunlash mumkin bo'lgan YAGONA sana.

    Billing faqat ACTIVE shartnomani hisoblaydi (`_contracts_for_date`).
    Shu sabab tugash sanasi = oxirgi hisoblangan kun bo'lishi SHART:
      * undan oldin — chiqarilgan hisoblanmalar shartnomadan tashqarida qolardi;
      * undan keyin — oradagi kunlar hech qachon hisoblanmasdi va «yo'qolgan
        hisoblanma» nazorati ham ularni ko'rmasdi (u faqat ACTIVE ni tekshiradi).
    Hali hisoblanmagan shartnoma uchun `None` (yakunlash emas, bekor qilish).
    """
    return last_billed_date(contract)


@transaction.atomic
def end_contract(contract: RentalContract, *, end_date: date | None, reason: str, actor) -> RentalContract:
    from core.dates import business_today

    contract = RentalContract.objects.select_for_update().select_related("market_place").get(pk=contract.pk)
    if contract.status != ContractStatus.ACTIVE:
        raise ConflictError("Faqat amaldagi shartnomani yakunlash mumkin.")
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValidationError("Yakunlash sababi majburiy (kamida 3 belgi).")

    billed = allowed_end_date(contract)
    before = {"status": contract.status, "end_date": str(contract.end_date) if contract.end_date else None}
    if billed is None:
        # Hech bir kun hisoblanmagan. Faqat kelajakda boshlanadigan shartnoma
        # bekor qilinadi; boshlanib, hisoblanmay qolgani — billing nazorati ishi.
        if contract.start_date <= business_today():
            raise ConflictError(
                "Shartnoma boshlangan, lekin hali hisoblanmagan. Avval kunlik hisoblashni "
                "o'tkazing (Sozlamalar → Hisoblash salomatligi)."
            )
        contract.status = ContractStatus.CANCELLED
        contract.note = ((f"{contract.note} · " if contract.note else "") + f"Bekor qilindi: {reason}")[:300]
        contract.save(update_fields=["status", "note", "updated_at"])
        _release_place(contract)
        audit.record(
            AuditAction.CONTRACT_ENDED, actor=actor, entity_type="RentalContract", entity_id=contract.id,
            before=before, after={"status": contract.status}, metadata={"reason": reason[:200]},
        )
        return contract

    if end_date is not None and end_date != billed:
        raise ConflictError(
            f"Tugash sanasi oxirgi hisoblangan kun bo'lishi kerak: {billed.isoformat()}."
        )
    end_date = billed
    contract.status = ContractStatus.ENDED
    contract.end_date = end_date
    contract.note = ((f"{contract.note} · " if contract.note else "") + f"Yakunlandi: {reason}")[:300]
    contract.save(update_fields=["status", "end_date", "note", "updated_at"])
    _release_place(contract)

    audit.record(
        AuditAction.CONTRACT_ENDED, actor=actor, entity_type="RentalContract", entity_id=contract.id,
        before=before, after={"status": contract.status, "end_date": end_date.isoformat()},
        metadata={"reason": reason[:200], "market_place": contract.market_place.code},
    )
    return contract


def _release_place(contract: RentalContract) -> None:
    place = contract.market_place
    if place.status == MarketPlaceStatus.OCCUPIED and not RentalContract.objects.filter(
        market_place=place, status=ContractStatus.ACTIVE
    ).exists():
        place.status = MarketPlaceStatus.AVAILABLE
        place.save(update_fields=["status", "updated_at"])


@transaction.atomic
def update_contract_note(contract: RentalContract, *, note: str, actor) -> RentalContract:
    note = (note or "").strip()[:300]
    before = {"note": contract.note}
    contract.note = note
    contract.save(update_fields=["note", "updated_at"])
    audit.record(AuditAction.CONTRACT_UPDATED, actor=actor, entity_type="RentalContract",
                 entity_id=contract.id, before=before, after={"note": note})
    return contract
