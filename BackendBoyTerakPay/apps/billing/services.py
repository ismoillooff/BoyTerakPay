"""
Billing servis qatlami.

Bu yerda ikkita qat'iy qoida amal qiladi:

  1. Yaratilgan hisoblanmaning SUMMASI hech qachon o'zgartirilmaydi.
     Xato bo'lsa — bekor qilinadi va yangi to'g'rilangan yozuv yaratiladi.
  2. UNPAID/PARTIAL/PAID holatlari qo'lda o'rnatilmaydi — ular to'lov
     taqsimotidan hosil qilinadi (`recalculate_status`).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.billing import billing_calendar, rates
from apps.billing.constants import (
    BillingRunStatus,
    ChargeSource,
    DailyChargeStatus,
    SkipReason,
)
from apps.billing.exceptions import (
    ChargeAlreadyExists,
    ChargeNotCancellable,
    OverlappingRatePeriod,
)
from apps.billing.models import BillingRun, DailyCharge, RentalRate
from apps.contracts.models import ContractStatus, RentalContract
from core.exceptions import DomainError, ValidationError

logger = logging.getLogger("boyterakpay.billing")

RUN_LOCK_TIMEOUT_SECONDS = 900


# ---------------------------------------------------------------- natija
@dataclass
class RunResult:
    billing_date: date
    dry_run: bool
    batch_id: uuid.UUID
    contracts_scanned: int = 0
    charges_created: int = 0
    charges_skipped: int = 0
    skip_breakdown: dict[str, int] = field(default_factory=dict)
    errors: list[dict] = field(default_factory=list)
    created_charge_ids: list[int] = field(default_factory=list)
    billing_run_id: int | None = None

    def note_skip(self, reason: str) -> None:
        self.charges_skipped += 1
        self.skip_breakdown[reason] = self.skip_breakdown.get(reason, 0) + 1

    def note_error(self, contract_id: int, code: str, message: str) -> None:
        self.errors.append(
            {"contract_id": contract_id, "code": code, "message": message}
        )

    @property
    def status(self) -> str:
        return (
            BillingRunStatus.COMPLETED_WITH_ERRORS
            if self.errors
            else BillingRunStatus.COMPLETED
        )


# ---------------------------------------------------------------- generatsiya
def generate_charges_for_date(
    billing_date: date,
    *,
    dry_run: bool = False,
    triggered_by=None,
    market_ids: list[int] | None = None,
    batch_id: uuid.UUID | None = None,
    command_args: dict | None = None,
) -> RunResult:
    """
    Berilgan kun uchun hisoblanmalarni yaratadi.

    Idempotent: qayta ishga tushirilganda mavjud hisoblanmalar qayta
    yaratilmaydi. Kafolat DB darajasida — `uq_daily_charge_contract_date_active`
    yagona indeksi. Ikkita jarayon bir vaqtda ishlasa ham dublikat paydo
    bo'lmaydi: ikkinchisi IntegrityError oladi va uni «mavjud» deb hisoblaydi.

    Qisman muvaffaqiyatsizlik: har bir hisoblanma O'Z tranzaksiyasida
    yaratiladi. Bitta shartnomadagi xato (masalan stavka topilmadi) qolgan
    yuzlab hisoblanmani bekor qilmaydi.
    """
    batch_id = batch_id or uuid.uuid4()
    result = RunResult(billing_date=billing_date, dry_run=dry_run, batch_id=batch_id)

    contracts = _contracts_for_date(billing_date, market_ids=market_ids)
    result.contracts_scanned = len(contracts)

    # Oldindan yuklash — N+1 dan himoya.
    contract_ids = [c.id for c in contracts]
    market_id_set = {c.market_place.sector.market_id for c in contracts}
    periods = rates.load_rate_periods(contract_ids)
    policies = billing_calendar.load_policies(market_id_set)
    exceptions = billing_calendar.load_calendar_exceptions(market_id_set, billing_date)
    pauses = billing_calendar.load_pauses(contract_ids)

    billing_run = None
    if not dry_run:
        billing_run = BillingRun.objects.create(
            batch_id=batch_id,
            billing_date=billing_date,
            status=BillingRunStatus.RUNNING,
            dry_run=False,
            contracts_scanned=result.contracts_scanned,
            triggered_by=triggered_by,
            command_args=command_args or {},
        )
        result.billing_run_id = billing_run.id
        audit.record(
            AuditAction.BILLING_RUN_STARTED,
            actor=triggered_by,
            entity_type="BillingRun",
            entity_id=billing_run.id,
            metadata={"billing_date": str(billing_date),
                      "contracts_scanned": result.contracts_scanned},
        )

    for contract in contracts:
        market_id = contract.market_place.sector.market_id
        try:
            decision = billing_calendar.evaluate(
                contract,
                billing_date,
                policy=policies.get(market_id),
                calendar_exception=exceptions.get(market_id),
                pauses=pauses.get(contract.id, []),
            )
            if not decision.should_charge:
                result.note_skip(decision.skip_reason)
                _maybe_audit_skip(contract, billing_date, decision.skip_reason)
                continue

            resolved = rates.resolve_rate(
                contract,
                billing_date,
                periods=periods.get(contract.id),
                calendar_exception=exceptions.get(market_id),
            )

            if dry_run:
                # Hech narsa yozilmaydi — faqat sanaladi.
                if DailyCharge.objects.filter(
                    contract=contract, billing_date=billing_date
                ).exclude(status=DailyChargeStatus.CANCELLED).exists():
                    result.note_skip(SkipReason.ALREADY_EXISTS)
                else:
                    result.charges_created += 1
                continue

            charge = _create_auto_charge(
                contract=contract,
                billing_date=billing_date,
                rate_tiyin=resolved.amount_tiyin,
                billing_run=billing_run,
            )
            if charge is None:
                result.note_skip(SkipReason.ALREADY_EXISTS)
            else:
                result.charges_created += 1
                result.created_charge_ids.append(charge.id)

        except DomainError as exc:
            # Stavka topilmadi / kesishgan / noto'g'ri — JIM o'tilmaydi.
            logger.warning(
                "billing_charge_error contract=%s date=%s code=%s",
                contract.id, billing_date, exc.code,
            )
            result.note_error(contract.id, exc.code, exc.message)
            if not dry_run:
                audit.record(
                    AuditAction.DAILY_CHARGE_SKIPPED,
                    outcome=AuditOutcome.FAILURE,
                    entity_type="RentalContract",
                    entity_id=contract.id,
                    metadata={
                        "billing_date": str(billing_date),
                        "error_code": exc.code,
                        "error_message": exc.message,
                    },
                )

    if billing_run is not None:
        _finalize_run(billing_run, result, triggered_by)

    return result


def _contracts_for_date(billing_date: date, *, market_ids=None) -> list[RentalContract]:
    """
    Shu kunda hisoblanishi mumkin bo'lgan shartnomalar.

    Filtr DB darajasida: faqat ACTIVE va sanani qamrab oladiganlar. Bu
    tugagan/bekor qilingan shartnomalarni umuman yuklamaslikni ta'minlaydi.
    """
    from django.db.models import Q

    queryset = (
        RentalContract.objects.filter(
            status=ContractStatus.ACTIVE, start_date__lte=billing_date
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=billing_date))
        .select_related(
            "tenant", "tenant__user", "market_place", "market_place__sector",
            "market_place__sector__market",
        )
        .order_by("id")
    )
    if market_ids:
        queryset = queryset.filter(market_place__sector__market_id__in=market_ids)
    return list(queryset)


def _create_auto_charge(
    *, contract: RentalContract, billing_date: date, rate_tiyin: int, billing_run
) -> DailyCharge | None:
    """
    Bitta hisoblanmani O'Z tranzaksiyasida yaratadi.

    Dublikat bo'lsa None qaytaradi. IntegrityError ni ushlash uchun alohida
    atomic blok shart: Django'da istisno ko'tarilgan tranzaksiyani davom
    ettirib bo'lmaydi.
    """
    try:
        with transaction.atomic():
            charge = DailyCharge.objects.create(
                contract=contract,
                tenant=contract.tenant,
                market_place=contract.market_place,
                market_place_code_snapshot=contract.market_place.code,
                tenant_name_snapshot=contract.tenant.name,
                billing_date=billing_date,
                rate_snapshot_tiyin=rate_tiyin,
                original_amount_tiyin=rate_tiyin,
                discount_amount_tiyin=0,
                payable_amount_tiyin=rate_tiyin,
                status=DailyChargeStatus.UNPAID,
                source=ChargeSource.AUTO_DAILY,
                billing_run=billing_run,
            )
            audit.record(
                AuditAction.DAILY_CHARGE_CREATED,
                entity_type="DailyCharge",
                entity_id=charge.id,
                after={
                    "billing_date": str(billing_date),
                    "market_place": charge.market_place_code_snapshot,
                    "payable_amount_tiyin": charge.payable_amount_tiyin,
                    "source": charge.source,
                },
            )
            return charge
    except IntegrityError:
        # Yagona indeks ishladi — boshqa jarayon (yoki oldingi yugurish)
        # allaqachon yaratgan. Bu XATO emas, idempotentlikning ishlashi.
        return None


def _maybe_audit_skip(contract, billing_date, reason) -> None:
    """
    Rutin o'tkazishlar sukut bo'yicha auditga yozilmaydi.

    Sabab: 2025-yilda tugagan shartnoma har kuni «oraliqdan tashqarida» deb
    yozilsa, jurnal har kuni o'nlab MA'NOSIZ qator bilan to'lib, haqiqiy
    hodisalarni ko'mib yuboradi. To'liq taqsimot BillingRun.skip_breakdown
    da saqlanadi. Kerak bo'lsa `BILLING_AUDIT_SKIPS=True` bilan yoqiladi.
    """
    from django.conf import settings

    if not getattr(settings, "BILLING_AUDIT_SKIPS", False):
        return
    audit.record(
        AuditAction.DAILY_CHARGE_SKIPPED,
        entity_type="RentalContract",
        entity_id=contract.id,
        metadata={"billing_date": str(billing_date), "reason": reason},
    )


def _finalize_run(billing_run: BillingRun, result: RunResult, triggered_by) -> None:
    billing_run.status = result.status
    billing_run.charges_created = result.charges_created
    billing_run.charges_skipped = result.charges_skipped
    billing_run.errors_count = len(result.errors)
    billing_run.skip_breakdown = result.skip_breakdown
    billing_run.errors = result.errors[:100]  # jurnal cheksiz o'smasin
    billing_run.finished_at = timezone.now()
    billing_run.save(
        update_fields=[
            "status", "charges_created", "charges_skipped", "errors_count",
            "skip_breakdown", "errors", "finished_at", "updated_at",
        ]
    )
    audit.record(
        AuditAction.BILLING_RUN_COMPLETED,
        actor=triggered_by,
        outcome=AuditOutcome.FAILURE if result.errors else AuditOutcome.SUCCESS,
        entity_type="BillingRun",
        entity_id=billing_run.id,
        metadata={
            "billing_date": str(result.billing_date),
            "contracts_scanned": result.contracts_scanned,
            "charges_created": result.charges_created,
            "charges_skipped": result.charges_skipped,
            "skip_breakdown": result.skip_breakdown,
            "errors_count": len(result.errors),
        },
    )


def mark_run_failed(billing_run: BillingRun, exc: Exception, triggered_by=None) -> None:
    billing_run.status = BillingRunStatus.FAILED
    billing_run.finished_at = timezone.now()
    billing_run.errors = [{"code": "unhandled", "message": str(exc)[:500]}]
    billing_run.errors_count = 1
    billing_run.save(
        update_fields=["status", "finished_at", "errors", "errors_count", "updated_at"]
    )
    audit.record(
        AuditAction.BILLING_RUN_FAILED,
        actor=triggered_by,
        outcome=AuditOutcome.FAILURE,
        entity_type="BillingRun",
        entity_id=billing_run.id,
        metadata={"error": str(exc)[:500]},
    )


# ---------------------------------------------------------------- qulf
class RunLock:
    """
    Maslahat xarakteridagi qulf — bir vaqtda ikkita scheduler ishlamasin.

    DIQQAT: bu qulf dublikatdan HIMOYA EMAS. Yagona haqiqiy kafolat —
    `uq_daily_charge_contract_date_active` DB indeksi. Qulf faqat behuda
    ishni kamaytiradi (28-talab).
    """

    def __init__(self, key: str, timeout: int = RUN_LOCK_TIMEOUT_SECONDS):
        self.key = f"billing:lock:{key}"
        self.timeout = timeout
        self.acquired = False

    def __enter__(self) -> "RunLock":
        self.acquired = cache.add(self.key, timezone.now().isoformat(), self.timeout)
        return self

    def __exit__(self, *exc_info) -> None:
        if self.acquired:
            cache.delete(self.key)


# ---------------------------------------------------------------- qo'lda amallar
@transaction.atomic
def create_manual_charge(
    *,
    contract: RentalContract,
    billing_date: date,
    actor,
    reason: str,
    amount_tiyin: int | None = None,
    discount_tiyin: int = 0,
    replaces: DailyCharge | None = None,
) -> DailyCharge:
    """
    Qo'lda hisoblanma yaratish (FINANCE_ADMIN / SUPER_ADMIN).

    Sabab MAJBURIY — bu DB constraint bilan ham majburlanadi.
    """
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Qo'lda hisoblanma uchun sabab majburiy.")

    if amount_tiyin is None:
        amount_tiyin = rates.get_effective_rate(contract, billing_date).amount_tiyin
    if amount_tiyin <= 0:
        raise ValidationError("Hisoblanma summasi musbat bo'lishi kerak.")
    if discount_tiyin < 0 or discount_tiyin > amount_tiyin:
        raise ValidationError("Chegirma 0 va asosiy summa orasida bo'lishi kerak.")

    exists = (
        DailyCharge.objects.filter(contract=contract, billing_date=billing_date)
        .exclude(status=DailyChargeStatus.CANCELLED)
        .exists()
    )
    if exists:
        raise ChargeAlreadyExists(
            f"{contract.market_place.code} uchun {billing_date} sanasida amaldagi "
            "hisoblanma bor. Avval uni bekor qiling."
        )

    charge = DailyCharge.objects.create(
        contract=contract,
        tenant=contract.tenant,
        market_place=contract.market_place,
        market_place_code_snapshot=contract.market_place.code,
        tenant_name_snapshot=contract.tenant.name,
        billing_date=billing_date,
        rate_snapshot_tiyin=amount_tiyin,
        original_amount_tiyin=amount_tiyin,
        discount_amount_tiyin=discount_tiyin,
        payable_amount_tiyin=amount_tiyin - discount_tiyin,
        status=DailyChargeStatus.UNPAID,
        source=ChargeSource.ADMIN_MANUAL,
        created_by=actor,
        manual_reason=reason,
        replaces=replaces,
    )
    audit.record(
        AuditAction.DAILY_CHARGE_MANUAL_CREATED,
        actor=actor,
        entity_type="DailyCharge",
        entity_id=charge.id,
        after={
            "billing_date": str(billing_date),
            "payable_amount_tiyin": charge.payable_amount_tiyin,
            "replaces_id": replaces.id if replaces else None,
        },
        metadata={"reason": reason},
    )
    return charge


@transaction.atomic
def cancel_charge(*, charge: DailyCharge, actor, reason: str) -> DailyCharge:
    """
    Hisoblanmani bekor qilish — destruktiv o'chirish O'RNIGA.

    Yozuv bazada qoladi, faqat holati CANCELLED bo'ladi va qarz hisobiga
    kirmay qo'yadi. Tarix hech qachon yo'qolmaydi (F-3 invarianti).
    """
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Bekor qilish uchun sabab majburiy.")
    if charge.status == DailyChargeStatus.CANCELLED:
        raise ChargeNotCancellable("Hisoblanma allaqachon bekor qilingan.")
    if charge.status == DailyChargeStatus.PAID:
        raise ChargeNotCancellable(
            "To'langan hisoblanma bekor qilinmaydi — avval to'lovni qaytaring "
            "(reversal)."
        )

    before = {"status": charge.status}
    charge.status = DailyChargeStatus.CANCELLED
    charge.cancelled_by = actor
    charge.cancelled_at = timezone.now()
    charge.cancel_reason = reason[:300]
    charge.save(
        update_fields=["status", "cancelled_by", "cancelled_at", "cancel_reason",
                       "updated_at"]
    )
    audit.record(
        AuditAction.DAILY_CHARGE_CANCELLED,
        actor=actor,
        entity_type="DailyCharge",
        entity_id=charge.id,
        before=before,
        after={"status": charge.status},
        metadata={"reason": reason[:300]},
    )
    return charge


@transaction.atomic
def exempt_charge(*, charge: DailyCharge, actor, reason: str) -> DailyCharge:
    """Hisoblanmadan ozod qilish — aniq biznes qarori, qarzga kirmaydi."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Ozod qilish uchun sabab majburiy.")
    if charge.status not in DailyChargeStatus.open_statuses():
        raise ChargeNotCancellable(
            "Faqat to'lanmagan yoki qisman to'langan hisoblanma ozod qilinadi."
        )

    before = {"status": charge.status}
    charge.status = DailyChargeStatus.EXEMPT
    charge.exempted_by = actor
    charge.exempt_reason = reason[:300]
    charge.save(update_fields=["status", "exempted_by", "exempt_reason", "updated_at"])
    audit.record(
        AuditAction.DAILY_CHARGE_EXEMPTED,
        actor=actor,
        entity_type="DailyCharge",
        entity_id=charge.id,
        before=before,
        after={"status": charge.status},
        metadata={"reason": reason[:300]},
    )
    return charge


def recalculate_status(charge: DailyCharge, paid_tiyin: int) -> str:
    """
    Holatni to'langan summadan HOSIL QILADI.

    Bu yagona joy bo'lib, UNPAID/PARTIAL/PAID shu yerda aniqlanadi.
    EXEMPT va CANCELLED — aniq biznes qarorlari, ular bu yerda o'zgarmaydi.
    """
    if charge.status in (DailyChargeStatus.CANCELLED, DailyChargeStatus.EXEMPT):
        return charge.status
    if paid_tiyin <= 0:
        return DailyChargeStatus.UNPAID
    if paid_tiyin >= charge.payable_amount_tiyin:
        return DailyChargeStatus.PAID
    return DailyChargeStatus.PARTIAL


# ---------------------------------------------------------------- stavka davri
@transaction.atomic
def create_rate_period(
    *,
    contract: RentalContract,
    amount_tiyin: int,
    valid_from: date,
    valid_to: date | None = None,
    actor=None,
    reason: str = "",
) -> RentalRate:
    """
    Yangi stavka davri qo'shadi.

    Kesishuv tekshiruvi shu yerda, IMMEDIATE tranzaksiya ichida — tekshiruv
    bilan yozuv orasiga boshqa jarayon kira olmaydi.
    """
    if amount_tiyin <= 0:
        raise ValidationError("Stavka musbat bo'lishi kerak.")
    if valid_to is not None and valid_to < valid_from:
        raise ValidationError("valid_to sanasi valid_from dan oldin bo'lolmaydi.")

    rates.assert_no_overlap(contract, valid_from, valid_to)

    try:
        period = RentalRate.objects.create(
            contract=contract,
            amount_tiyin=amount_tiyin,
            valid_from=valid_from,
            valid_to=valid_to,
            reason=reason[:200],
            created_by=actor,
        )
    except IntegrityError as exc:
        raise OverlappingRatePeriod(
            "Stavka davri mavjud davr bilan ziddiyatda."
        ) from exc

    audit.record(
        AuditAction.RENTAL_RATE_CREATED,
        actor=actor,
        entity_type="RentalRate",
        entity_id=period.id,
        after={
            "contract_id": contract.id,
            "amount_tiyin": amount_tiyin,
            "valid_from": str(valid_from),
            "valid_to": str(valid_to) if valid_to else None,
        },
        metadata={"reason": reason[:200]},
    )
    return period
