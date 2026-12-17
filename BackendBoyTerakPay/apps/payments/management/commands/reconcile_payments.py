"""
To'lovlarni solishtirish (§47).

QAT'IY QOIDA: bu buyruq HECH QACHON moliyaviy holatni o'zgartirmaydi.
U faqat nomuvofiqlikni topadi va hisobot beradi. Tuzatish alohida, aniq
amal orqali (`apply_payment_correction`), sabab va audit bilan.

Sabab: «provayderda to'langan, bizda kutilmoqda» holatini avtomatik
tasdiqlash provayder javobi eskirgan yoki noto'g'ri talqin qilingan
bo'lsa soxta to'lov yaratardi.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction, AuditOutcome
from apps.payments import providers as provider_registry
from apps.payments.constants import (
    ONLINE_PROVIDERS,
    PaymentMethod,
    PaymentStatus,
    ProviderTransactionStatus,
)
from apps.payments.models import (
    CreditEntry,
    Payment,
    PaymentAllocation,
    ProviderTransaction,
)
from core.dates import business_today


class Mismatch:
    """Topilgan nomuvofiqlik kodlari — DocsBoyTerakPay/payment-reconciliation.md."""

    PENDING_STALE = "PENDING_STALE"
    PROVIDER_PAID_LOCAL_PENDING = "PROVIDER_PAID_LOCAL_PENDING"
    LOCAL_PAID_PROVIDER_CANCELLED = "LOCAL_PAID_PROVIDER_CANCELLED"
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    ALLOCATION_GAP = "ALLOCATION_GAP"
    DOUBLE_ALLOCATION = "DOUBLE_ALLOCATION"
    PREPARE_WITHOUT_COMPLETE = "PREPARE_WITHOUT_COMPLETE"
    MISSING_PROVIDER_TRANSACTION = "MISSING_PROVIDER_TRANSACTION"
    LOCAL_CONFIRMED_PROVIDER_NOT_SUCCEEDED = (
        "LOCAL_CONFIRMED_PROVIDER_NOT_SUCCEEDED"
    )
    DUPLICATE_PROVIDER_REFERENCE = "DUPLICATE_PROVIDER_REFERENCE"


#: Darhol aralashuv talab qiladigan kodlar — chiqish kodi 1 bo'ladi.
CRITICAL = {
    Mismatch.PROVIDER_PAID_LOCAL_PENDING,
    Mismatch.LOCAL_PAID_PROVIDER_CANCELLED,
    Mismatch.AMOUNT_MISMATCH,
    Mismatch.DOUBLE_ALLOCATION,
    Mismatch.LOCAL_CONFIRMED_PROVIDER_NOT_SUCCEEDED,
    Mismatch.DUPLICATE_PROVIDER_REFERENCE,
}


class Command(BaseCommand):
    help = (
        "To'lovlarni provayder yozuvlari bilan solishtiradi. "
        "HECH NARSANI O'ZGARTIRMAYDI — faqat hisobot beradi."
    )

    def add_arguments(self, parser):
        parser.add_argument("--provider", choices=["payme", "click", "mock"])
        parser.add_argument("--date", help="Bitta biznes kuni (YYYY-MM-DD)")
        parser.add_argument("--date-from", dest="date_from")
        parser.add_argument("--date-to", dest="date_to")
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Hech narsa yozilmaydi. Buyruq baribir read-only.",
        )
        parser.add_argument("--json", action="store_true", dest="as_json")
        parser.add_argument(
            "--no-audit", action="store_true",
            help="Nomuvofiqliklarni audit jurnaliga yozmaslik.",
        )

    def handle(self, *args, **options):
        date_from, date_to = self._resolve_range(options)
        providers = self._resolve_providers(options.get("provider"))

        findings: list[dict] = []
        checked = 0
        for provider in providers:
            rows, provider_findings = self._check_provider(
                provider, date_from, date_to
            )
            checked += rows
            findings.extend(provider_findings)

        findings.extend(
            self._check_payment_side(providers, date_from, date_to)
        )
        findings.extend(self._check_allocations(providers, date_from, date_to))
        findings.extend(self._check_duplicate_references(providers))

        # Stale ogohlantirish sana oynasiga bog'lanmaydi: scheduler kecha/bugun
        # oynasidan eski tashlab ketilgan intentlarni ham ko'rishi shart.
        findings.extend(self._check_stale_pending())

        if not options["no_audit"]:
            for item in findings:
                audit.record(
                    AuditAction.PAYMENT_RECONCILIATION_MISMATCH,
                    outcome=AuditOutcome.FAILURE,
                    entity_type="Payment",
                    entity_id=item.get("payment_id", ""),
                    metadata={k: v for k, v in item.items() if k != "payment_id"},
                )

        if options["as_json"]:
            self.stdout.write(json.dumps({
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
                "providers": providers,
                "checked": checked,
                "findings": findings,
            }, ensure_ascii=False))
        else:
            self._render(providers, date_from, date_to, checked, findings)

        if any(f["code"] in CRITICAL for f in findings):
            # Monitoring shu chiqish kodi bo'yicha ogohlantiradi.
            raise SystemExit(1)

    # ------------------------------------------------------------ oraliq
    @staticmethod
    def _parse(value, name):
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except (TypeError, ValueError) as exc:
            raise CommandError(f"{name} formati noto'g'ri (YYYY-MM-DD).") from exc

    def _resolve_range(self, options):
        if options.get("date"):
            day = self._parse(options["date"], "--date")
            return day, day
        if options.get("date_from") or options.get("date_to"):
            start = (
                self._parse(options["date_from"], "--date-from")
                if options.get("date_from") else business_today()
            )
            end = (
                self._parse(options["date_to"], "--date-to")
                if options.get("date_to") else business_today()
            )
            if end < start:
                raise CommandError("--date-to --date-from dan oldin bo'lolmaydi.")
            return start, end
        # Sukut: kecha va bugun — kechikkan callback shu oynaga tushadi.
        today = business_today()
        return today - timedelta(days=1), today

    @staticmethod
    def _resolve_providers(selected):
        if selected:
            return [selected.upper()]
        enabled = provider_registry.available_providers()
        return enabled or list(ONLINE_PROVIDERS)

    # ------------------------------------------------------------ tekshiruv
    def _check_provider(self, provider: str, date_from, date_to):
        rows = list(
            ProviderTransaction.objects.filter(
                provider=provider,
                received_at__date__gte=date_from,
                received_at__date__lte=date_to,
            ).select_related("payment")
        )
        findings = []
        for row in rows:
            payment = row.payment
            local_paid = payment.status == PaymentStatus.CONFIRMED
            provider_paid = row.status == ProviderTransactionStatus.SUCCEEDED
            provider_cancelled = row.status == ProviderTransactionStatus.CANCELLED

            if provider_paid and not local_paid:
                findings.append(self._finding(
                    Mismatch.PROVIDER_PAID_LOCAL_PENDING, payment, row,
                    hint="Provayder to'lovni o'tkazgan, lekin bizda tasdiqlanmagan.",
                ))
            if local_paid and provider_cancelled:
                findings.append(self._finding(
                    Mismatch.LOCAL_PAID_PROVIDER_CANCELLED, payment, row,
                    hint="Bizda tasdiqlangan, provayderda bekor qilingan.",
                ))
            if row.amount_tiyin != payment.amount_tiyin:
                findings.append(self._finding(
                    Mismatch.AMOUNT_MISMATCH, payment, row,
                    hint="Provayder tranzaksiyasi summasi to'lov summasiga teng emas.",
                ))
            if (
                provider == "CLICK"
                and row.status == ProviderTransactionStatus.CREATED
                and row.received_at < timezone.now() - timedelta(hours=24)
            ):
                findings.append(self._finding(
                    Mismatch.PREPARE_WITHOUT_COMPLETE, payment, row,
                    hint="Prepare 24 soatdan beri Complete'siz turibdi.",
                ))

        return len(rows), findings

    def _check_payment_side(self, providers, date_from, date_to) -> list[dict]:
        """Provider qatoridan boshlanmaydigan nomuvofiqliklarni topadi."""
        from django.conf import settings

        cutoff = timezone.now() - timedelta(
            minutes=int(getattr(settings, "PAYMENT_PENDING_ALERT_MINUTES", 30))
        )
        payments = Payment.objects.filter(
            method=PaymentMethod.ONLINE,
            provider__in=providers,
            business_date__gte=date_from,
            business_date__lte=date_to,
        ).prefetch_related("provider_transactions")
        findings = []
        for payment in payments:
            rows = list(payment.provider_transactions.all())
            provider_rows = [r for r in rows if r.provider == payment.provider]
            has_success = any(
                r.status == ProviderTransactionStatus.SUCCEEDED
                for r in provider_rows
            )
            missing_is_actionable = (
                payment.status == PaymentStatus.CONFIRMED
                or (
                    payment.status == PaymentStatus.PENDING
                    and payment.created_at < cutoff
                )
            )
            if not provider_rows and missing_is_actionable:
                findings.append({
                    "code": Mismatch.MISSING_PROVIDER_TRANSACTION,
                    "payment_id": str(payment.public_id),
                    "provider": payment.provider,
                    "local_status": payment.status,
                    "amount_tiyin": payment.amount_tiyin,
                    "hint": (
                        "Tasdiqlangan yoki eskirgan online to'lov uchun "
                        "ProviderTransaction topilmadi."
                    ),
                })
            if payment.status == PaymentStatus.CONFIRMED and not has_success:
                findings.append({
                    "code": Mismatch.LOCAL_CONFIRMED_PROVIDER_NOT_SUCCEEDED,
                    "payment_id": str(payment.public_id),
                    "provider": payment.provider,
                    "local_status": payment.status,
                    "amount_tiyin": payment.amount_tiyin,
                    "hint": (
                        "Ichki to'lov tasdiqlangan, ammo muvaffaqiyatli "
                        "provayder tranzaksiyasi yo'q."
                    ),
                })
        return findings

    def _check_allocations(self, providers, date_from, date_to) -> list[dict]:
        payments = (
            Payment.objects.filter(
                method=PaymentMethod.ONLINE,
                status=PaymentStatus.CONFIRMED,
            )
            .filter(
                Q(provider__in=providers)
                | Q(provider_transactions__provider__in=providers)
            )
            .filter(
                Q(business_date__gte=date_from, business_date__lte=date_to)
                | Q(
                    provider_transactions__received_at__date__gte=date_from,
                    provider_transactions__received_at__date__lte=date_to,
                )
            )
            .distinct()
        )
        findings = []
        for payment in payments:
            findings.extend(self._check_allocation(payment))
        return findings

    @staticmethod
    def _check_duplicate_references(providers) -> list[dict]:
        duplicates = (
            ProviderTransaction.objects.filter(
                provider__in=providers
            )
            .exclude(provider_reference="")
            .values("provider", "provider_reference")
            .annotate(reference_count=Count("id"))
            .filter(reference_count__gt=1)
        )
        return [
            {
                "code": Mismatch.DUPLICATE_PROVIDER_REFERENCE,
                "payment_id": "",
                "provider": row["provider"],
                "provider_reference": row["provider_reference"],
                "reference_count": row["reference_count"],
                "hint": "Bitta provayder reference bir nechta qatorga bog'langan.",
            }
            for row in duplicates[:200]
        ]

    @staticmethod
    def _check_allocation(payment) -> list[dict]:
        """F-1: Σ(allocation) + Σ(credit) == amount, va hech qachon ortiq emas."""
        if payment.status != PaymentStatus.CONFIRMED:
            return []
        allocated = (
            PaymentAllocation.objects.filter(payment=payment)
            .aggregate(total=Sum("amount_tiyin"))["total"] or 0
        )
        credited = (
            CreditEntry.objects.filter(payment=payment)
            .aggregate(total=Sum("amount_tiyin"))["total"] or 0
        )
        findings = []
        if allocated > payment.amount_tiyin:
            findings.append({
                "code": Mismatch.DOUBLE_ALLOCATION,
                "payment_id": str(payment.public_id),
                "amount_tiyin": payment.amount_tiyin,
                "allocated_tiyin": allocated,
                "hint": "Σ(taqsimot) to'lov summasidan KATTA — F-1 buzilgan.",
            })
        elif allocated + credited != payment.amount_tiyin:
            findings.append({
                "code": Mismatch.ALLOCATION_GAP,
                "payment_id": str(payment.public_id),
                "amount_tiyin": payment.amount_tiyin,
                "allocated_tiyin": allocated,
                "credited_tiyin": credited,
                "hint": "Taqsimot va avans yig'indisi to'lov summasiga teng emas.",
            })
        return findings

    @staticmethod
    def _check_stale_pending() -> list[dict]:
        from django.conf import settings

        minutes = int(getattr(settings, "PAYMENT_PENDING_ALERT_MINUTES", 30))
        cutoff = timezone.now() - timedelta(minutes=minutes)
        stale = Payment.objects.filter(
            method=PaymentMethod.ONLINE,
            status=PaymentStatus.PENDING,
            created_at__lt=cutoff,
        )
        return [
            {
                "code": Mismatch.PENDING_STALE,
                "payment_id": str(p.public_id),
                "provider": p.provider or None,
                "amount_tiyin": p.amount_tiyin,
                "created_at": p.created_at.isoformat(),
                "hint": f"{minutes} daqiqadan uzoq PENDING holatida.",
            }
            for p in stale[:200]
        ]

    @staticmethod
    def _finding(code, payment, row, *, hint) -> dict:
        return {
            "code": code,
            "payment_id": str(payment.public_id),
            "provider": row.provider,
            "provider_event_id": row.provider_event_id,
            "local_status": payment.status,
            "provider_status": row.status,
            "provider_state": row.provider_state,
            "amount_tiyin": payment.amount_tiyin,
            "provider_amount_tiyin": row.amount_tiyin,
            "hint": hint,
        }

    # ------------------------------------------------------------ chiqish
    def _render(self, providers, date_from, date_to, checked, findings):
        period = (
            date_from.isoformat() if date_from == date_to
            else f"{date_from.isoformat()} … {date_to.isoformat()}"
        )
        self.stdout.write(
            f"\n{', '.join(providers)} · {period} · {checked} tranzaksiya tekshirildi\n"
        )
        if not findings:
            self.stdout.write(self.style.SUCCESS("  Nomuvofiqlik topilmadi.\n"))
            return

        counts: dict[str, int] = {}
        for item in findings:
            counts[item["code"]] = counts.get(item["code"], 0) + 1
        for code, count in sorted(counts.items()):
            marker = "  ← ARALASHUV KERAK" if code in CRITICAL else ""
            self.stdout.write(f"  {code:<32}{count:>4}{marker}")

        self.stdout.write("")
        for item in findings[:50]:
            self.stdout.write(f"  {item['code']}")
            for key, value in item.items():
                if key in ("code", "hint"):
                    continue
                self.stdout.write(f"    {key}={value}")
            self.stdout.write(f"    tavsiya: {item['hint']}\n")

        self.stdout.write(
            self.style.WARNING(
                "\nHech narsa o'zgartirilmadi (read-only). Tuzatish uchun: "
                "manage.py apply_payment_correction\n"
            )
        )
