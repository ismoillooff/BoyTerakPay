"""
Bozor sotuvchilarini CSV'dan import qilish (bir martalik boshlang'ich yuklash).

CSV ustunlari: row_no, market_name, seller_full_name, place_numbers,
daily_rent_raw, trade_type, phone_numbers, note.

Qoidalar:
  * `1-54` diapazon EMAS — ikkita alohida joy (`1`, `54`); `;` qismlarni ajratadi;
  * `Rasta-N` — bitta joy kodi; `00-00`, `-`, bo'sh — needs_review;
  * `daily_rent_raw` — ming so'm: 200 → 200 000 so'm → 20 000 000 tiyin; bu QATOR
    (sotuvchi shu joylar) uchun JAMI kunlik summa — joylarga teng bo'linadi
    (`1-54`, 200 → har joy 100 000), qoldiq tiyin birinchi joyga;
  * birinchi telefon — login, qolganlari ijarachi izohiga;
  * bir telefon turli ismlarda — keyingi qator needs_review (hisob birlashib ketmasin).

Idempotent: user telefon bo'yicha, ijarachi (user, bozor) bo'yicha, joy (bozor, kod)
bo'yicha, shartnoma joydagi ACTIVE shartnoma bo'yicha topiladi. Qayta ishga
tushirish dublikat yaratmaydi. Stavka `RentalContract.daily_rate` (bazaviy)
— alohida `RentalRate` davri kerak emas (billing bazaviy stavkaga qaytadi).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date

from django.db import transaction
from django.utils.text import slugify

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.contracts.models import ContractStatus, RentalContract
from apps.markets.models import Market, Organization
from apps.roles.constants import Role
from apps.roles.models import RoleAssignment, RoleAssignmentStatus
from apps.sectors.models import Sector
from apps.shops.models import MarketPlace, MarketPlaceStatus
from apps.tenants.models import Tenant
from apps.users.constants import UserStatus
from apps.users.models import User
from core.phone import PhoneError, mask_phone, normalize_phone

SECTOR_CODE = "EKO"
SECTOR_NAME = "Asosiy qator"
SOURCE = "import_market_sellers"


class ReviewError(ValueError):
    """Qator avtomatik import qilinmaydi — inson tekshiruvi kerak."""


# ================================================================ parserlar
_NUM_PAIR = re.compile(r"^(\d+)\s*-\s*(\d+)$")
_NUM = re.compile(r"^\d+$")


def parse_places(raw: str) -> list[str]:
    """`1-54` → [1, 54]; `9-46; 10-45` → [9, 46, 10, 45]; `Rasta-1` → [Rasta-1]."""
    text = (raw or "").strip()
    if not text or text == "-":
        raise ReviewError("joy raqami yo'q")
    codes: list[str] = []
    for part in (p.strip() for p in text.split(";")):
        if not part:
            continue
        if re.match(r"^(rasta|раста)\s*-", part, re.IGNORECASE):
            codes.append(re.sub(r"\s+", "", part))
            continue
        pair = _NUM_PAIR.match(part)
        if pair:
            codes.extend(pair.groups())
        elif _NUM.match(part):
            codes.append(part)
        else:
            raise ReviewError(f"joy raqami tushunarsiz: {part!r}")
    if not codes:
        raise ReviewError("joy raqami yo'q")
    if any(int(c) == 0 for c in codes if c.isdigit()):
        raise ReviewError(f"joy raqami noaniq: {text!r}")
    if len(set(codes)) != len(codes):
        raise ReviewError(f"joy raqami takrorlangan: {text!r}")
    return codes


def parse_rent_tiyin(raw: str) -> int:
    """Ming so'mdagi butun son → tiyin: 200 → 20 000 000."""
    text = (raw or "").strip().replace(" ", "")
    if not text:
        raise ReviewError("patta summasi yo'q")
    if not _NUM.match(text):
        raise ReviewError(f"patta summasi tushunarsiz: {raw!r}")
    thousands = int(text)
    if thousands <= 0 or thousands > 10_000:
        raise ReviewError(f"patta summasi chegaradan tashqarida: {raw!r}")
    return thousands * 1000 * 100


def split_rent(total_tiyin: int, count: int) -> list[int]:
    """Jami summani joylarga teng bo'ladi; yig'indi aynan `total_tiyin`."""
    base, rest = divmod(total_tiyin, count)
    return [base + (1 if i < rest else 0) for i in range(count)]


def parse_phones(raw: str) -> tuple[str, list[str]]:
    """`88 700-31-39; 95 730-96-93` → ('+998887003139', ['+998957309693'])."""
    parts = [p.strip() for p in re.split(r"[;,/]", raw or "") if p.strip()]
    if not parts:
        raise ReviewError("telefon yo'q")
    phones: list[str] = []
    for part in parts:
        try:
            phone = normalize_phone(part)
        except PhoneError as exc:
            raise ReviewError(f"telefon noto'g'ri: {part!r}") from exc
        if phone not in phones:
            phones.append(phone)
    return phones[0], phones[1:]


# ================================================================ reja
@dataclass
class RowPlan:
    row_no: str
    market_name: str
    full_name: str
    raw_places: str
    trade_type: str
    note: str
    codes: list[str] = field(default_factory=list)
    rate_tiyin: int | None = None
    phone: str | None = None
    extra_phones: list[str] = field(default_factory=list)
    review: list[str] = field(default_factory=list)


def read_rows(path: str) -> list[RowPlan]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"row_no", "market_name", "seller_full_name", "place_numbers", "daily_rent_raw",
                   "trade_type", "phone_numbers", "note"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV ustunlari yetishmaydi: {sorted(missing)}")
        rows = []
        for raw in reader:
            plan = RowPlan(
                row_no=(raw["row_no"] or "").strip(),
                market_name=" ".join((raw["market_name"] or "").split()),
                full_name=" ".join((raw["seller_full_name"] or "").split()),
                raw_places=(raw["place_numbers"] or "").strip(),
                trade_type=" ".join((raw["trade_type"] or "").split())[:120],
                note=(raw["note"] or "").strip(),
            )
            for fn, target in ((parse_places, "codes"), (parse_rent_tiyin, "rate_tiyin")):
                try:
                    setattr(plan, target, fn(raw[{"codes": "place_numbers", "rate_tiyin": "daily_rent_raw"}[target]]))
                except ReviewError as exc:
                    plan.review.append(str(exc))
            try:
                plan.phone, plan.extra_phones = parse_phones(raw["phone_numbers"])
            except ReviewError as exc:
                plan.review.append(str(exc))
            if not plan.full_name:
                plan.review.append("ism yo'q")
            if not plan.market_name:
                plan.review.append("bozor nomi yo'q")
            if not plan.trade_type:
                plan.review.append("savdo turi yo'q")
            if "needs_review" in plan.note.lower() and not plan.review:
                plan.review.append(f"izohda needs_review: {plan.note}")
            rows.append(plan)
    _cross_checks(rows)
    return rows


def _cross_checks(rows: list[RowPlan]) -> None:
    """Fayl ichidagi ziddiyatlar: bir telefon — turli ism; bir joy — ikki qator."""
    owner: dict[str, RowPlan] = {}
    for row in rows:
        if not row.phone:
            continue
        first = owner.setdefault(row.phone, row)
        if first is not row and first.full_name.casefold() != row.full_name.casefold():
            row.review.append(f"telefon {row.phone} {first.row_no}-qatordagi «{first.full_name}» bilan bir xil")
    seen: dict[tuple[str, str], RowPlan] = {}
    for row in rows:
        for code in row.codes:
            key = (row.market_name.casefold(), code.casefold())
            other = seen.setdefault(key, row)
            if other is not row:
                row.review.append(f"joy {code} {other.row_no}-qatorda ham bor")


# ================================================================ bajarish
@dataclass
class Report:
    total_rows: int = 0
    rows_ready: int = 0
    needs_review: int = 0
    markets_to_create: int = 0
    sectors_to_create: int = 0
    users_to_create: int = 0
    users_existing: int = 0
    roles_to_grant: int = 0
    tenants_to_create: int = 0
    tenants_existing: int = 0
    places_to_create: int = 0
    places_existing: int = 0
    contracts_to_create: int = 0
    contracts_existing: int = 0
    contracts_rate_corrected: int = 0
    rates_to_create: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    review_rows: list[str] = field(default_factory=list)

    def counters(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if isinstance(v, int)}


class _Rollback(Exception):
    pass


def run_import(
    path: str, *, start_date: date, apply: bool, organization: Organization | None = None,
    correct_unbilled_rates: bool = False,
) -> Report:
    """
    Dry-run va apply BIR XIL kod yo'lidan o'tadi; dry-run oxirida tranzaksiya
    orqaga qaytariladi — hisobot haqiqiy bazaga nisbatan aniq bo'ladi.
    Apply'da birorta xato bo'lsa — hech narsa saqlanmaydi.
    """
    rows = read_rows(path)
    report = Report(total_rows=len(rows))
    try:
        with transaction.atomic():
            _execute(rows, report, start_date=start_date, organization=organization,
                     correct_rates=correct_unbilled_rates)
            if not apply or report.errors:
                raise _Rollback
    except _Rollback:
        pass
    return report


def _execute(rows: list[RowPlan], report: Report, *, start_date: date, organization, correct_rates: bool) -> None:
    markets: dict[str, Market] = {}
    for row in rows:
        if row.review:
            report.needs_review += 1
            report.skipped += 1
            report.review_rows.append(f"{row.row_no}. {row.full_name} [{row.raw_places or '—'}]: " + "; ".join(row.review))
            continue
        report.rows_ready += 1
        market = markets.get(row.market_name.casefold())
        if market is None:
            market = markets[row.market_name.casefold()] = _market(row.market_name, report, organization)
        sector = _sector(market, report)
        _seller_row(row, market, sector, report, start_date, correct_rates)


def _market(name: str, report: Report, organization) -> Market:
    market = Market.objects.filter(name__iexact=name).first()
    if market:
        return market
    org = organization or Organization.objects.order_by("id").first()
    if org is None or (organization is None and Organization.objects.count() > 1):
        raise ValueError("Tashkilotni aniqlab bo'lmadi — --organization bering.")
    market = Market.objects.create(organization=org, name=name, code=slugify(name, allow_unicode=False)[:32] or "market")
    report.markets_to_create += 1
    audit.record(AuditAction.STRUCTURE_CREATED, entity_type="Market", entity_id=market.id,
                 after={"name": market.name, "code": market.code}, metadata={"source": SOURCE})
    return market


def _sector(market: Market, report: Report) -> Sector:
    sector = Sector.objects.filter(market=market, code=SECTOR_CODE).first()
    if sector:
        return sector
    sector = Sector.objects.create(market=market, code=SECTOR_CODE, name=SECTOR_NAME)
    report.sectors_to_create += 1
    audit.record(AuditAction.STRUCTURE_CREATED, entity_type="Sector", entity_id=sector.id,
                 after={"market": market.code, "code": sector.code}, metadata={"source": SOURCE})
    return sector


def _seller_row(row: RowPlan, market: Market, sector: Sector, report: Report, start_date: date,
                correct_rates: bool = False) -> None:
    user = User.objects.filter(phone_normalized=row.phone).first()
    if user is not None and user.status == UserStatus.TERMINATED:
        report.errors.append(f"{row.row_no}: {row.phone} to'xtatilgan hisobga tegishli")
        return
    user_created = user is None
    if user_created:
        user = User.objects.create_user(phone=row.phone, full_name=row.full_name, status=UserStatus.INVITED,
                                        notes=f"Import: {SOURCE}")
        report.users_to_create += 1
    else:
        report.users_existing += 1
        if user.full_name.casefold() != row.full_name.casefold():
            report.warnings.append(f"{row.row_no}: {mask_phone(row.phone)} mavjud hisob nomi «{user.full_name}» — o'zgartirilmadi")

    _, role_created = RoleAssignment.objects.get_or_create(
        user=user, role=Role.SELLER, organization=None, market=None, sector=None,
        status=RoleAssignmentStatus.ACTIVE,
    )
    report.roles_to_grant += int(role_created)

    tenant, tenant_created = Tenant.objects.get_or_create(user=user, market=market)
    report.tenants_to_create += int(tenant_created)
    report.tenants_existing += int(not tenant_created)
    extras = [p for p in row.extra_phones if p not in tenant.notes]
    if extras:
        tenant.notes = (tenant.notes + "\n" if tenant.notes else "") + "Qo'shimcha telefon: " + ", ".join(extras)
        tenant.save(update_fields=["notes", "updated_at"])

    new_contracts = []
    rates = dict(zip(row.codes, split_rent(row.rate_tiyin, len(row.codes)), strict=True))
    for code in row.codes:
        rate = rates[code]
        place = MarketPlace.objects.filter(sector__market=market, code__iexact=code).first()
        if place is None:
            place = MarketPlace.objects.create(sector=sector, code=code, status=MarketPlaceStatus.AVAILABLE)
            report.places_to_create += 1
            audit.record(AuditAction.STRUCTURE_CREATED, entity_type="MarketPlace", entity_id=place.id,
                         after={"market": market.code, "code": code}, metadata={"source": SOURCE})
        else:
            report.places_existing += 1
        active = RentalContract.objects.filter(market_place=place, status=ContractStatus.ACTIVE).select_related("tenant").first()
        if active is not None:
            if active.tenant_id != tenant.id:
                report.errors.append(f"{row.row_no}: joy {code} band — joriy ijarachi {active.tenant.name}")
                continue
            report.contracts_existing += 1
            if active.daily_rate != rate:
                if correct_rates and _unbilled(active):
                    _correct_rate(active, rate, row)
                    report.contracts_rate_corrected += 1
                else:
                    report.warnings.append(
                        f"{row.row_no}: joy {code} mavjud stavka {active.daily_rate} ≠ fayldagi {rate} tiyin — "
                        "o'zgartirilmadi (hisoblanmasi bor yoki boshlangan: tarif o'zgarishi orqali)"
                    )
            if not active.trade_type:
                active.trade_type = row.trade_type
                active.save(update_fields=["trade_type", "updated_at"])
            continue
        contract = RentalContract(tenant=tenant, market_place=place, daily_rate=rate, start_date=start_date,
                                  status=ContractStatus.ACTIVE, trade_type=row.trade_type, note=row.note[:300])
        try:
            contract.full_clean()
        except Exception as exc:  # noqa: BLE001 — hisobotga aylantiriladi
            report.errors.append(f"{row.row_no}: joy {code} shartnomasi: {exc}")
            continue
        contract.save()
        place.status = MarketPlaceStatus.OCCUPIED
        place.save(update_fields=["status", "updated_at"])
        report.contracts_to_create += 1
        new_contracts.append(contract)
        audit.record(AuditAction.CONTRACT_CREATED, entity_type="RentalContract", entity_id=contract.id,
                     after={"market_place": code, "tenant": tenant.name, "daily_rate_tiyin": rate,
                            "row_total_tiyin": row.rate_tiyin,
                            "trade_type": row.trade_type, "start_date": str(start_date)},
                     metadata={"source": SOURCE, "row_no": row.row_no})

    if user_created:
        audit.record(AuditAction.SELLER_CREATED, entity_type="User", entity_id=user.id,
                     after={"full_name": user.full_name, "phone_masked": mask_phone(user.phone_normalized),
                            "market": market.code, "places": row.codes},
                     metadata={"source": SOURCE, "row_no": row.row_no, "contracts": [c.id for c in new_contracts]})


def _unbilled(contract: RentalContract) -> bool:
    """Hali boshlanmagan va birorta hisoblanmasi yo'q shartnoma — moliyaviy iz yo'q."""
    from apps.billing.models import DailyCharge
    from core.dates import business_today

    return contract.start_date > business_today() and not DailyCharge.objects.filter(contract=contract).exists()


def _correct_rate(contract: RentalContract, rate: int, row: RowPlan) -> None:
    before = {"daily_rate_tiyin": contract.daily_rate}
    contract.daily_rate = rate
    contract.save(update_fields=["daily_rate", "updated_at"])
    audit.record(
        AuditAction.CONTRACT_UPDATED, entity_type="RentalContract", entity_id=contract.id,
        before=before, after={"daily_rate_tiyin": rate},
        metadata={"source": SOURCE, "row_no": row.row_no, "row_total_tiyin": row.rate_tiyin,
                  "reason": "Import tuzatishi: patta summasi qator uchun jami — joylarga bo'lindi (boshlanmagan, hisoblanmasiz)"},
    )
