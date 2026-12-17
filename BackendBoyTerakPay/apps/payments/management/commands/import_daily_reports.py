"""Import historical cash receipts through payment services, with reference-row matching.

Source amounts are thousands of UZS. Does not infer changes to contractual rent,
create monthly payments, or interpret notes as additional cash receipts.
"""
import hashlib
import json
from datetime import date, datetime, time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.audit.constants import AuditAction
from apps.audit.models import AuditLog
from apps.contracts.importer import parse_places
from apps.contracts.models import RentalContract
from apps.markets.models import Market
from apps.payments import services
from apps.payments.constants import PaymentMethod, PaymentSource, PaymentStatus
from apps.payments.models import Payment
from apps.reports.models import MaintenanceNote
from apps.users.models import User


class Command(BaseCommand):
    help = 'Import supplied historical cash reports; backup before --apply.'

    def add_arguments(self, parser):
        parser.add_argument('source')
        parser.add_argument('--date', action='append', required=True, dest='dates')
        parser.add_argument('--market-id', type=int, required=True)
        parser.add_argument('--collector-id', type=int, required=True)
        parser.add_argument('--actor-id', type=int, required=True)
        parser.add_argument('--reference-date', required=True)
        parser.add_argument('--source-unit', choices=['thousand-uzs'], required=True)
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--dry-run', action='store_true')
        mode.add_argument('--apply', action='store_true')

    def handle(self, *args, **options):
        try:
            reports = json.loads(Path(options['source']).read_text())
            selected = [r for r in reports if r['report_date'] in options['dates']]
            if {r['report_date'] for r in selected} != set(options['dates']):
                raise ValueError('A requested report date is missing.')
            if len(selected) != len(set(options['dates'])):
                raise ValueError('Duplicate report date.')
            market = Market.objects.get(pk=options['market_id'])
            collector = User.objects.get(pk=options['collector_id'])
            actor = User.objects.get(pk=options['actor_id'], is_superuser=True)
            with transaction.atomic():
                for report in sorted(selected, key=lambda r: r['report_date']):
                    self.import_report(report, market, collector, actor, options['reference_date'])
                if options['dry_run']:
                    transaction.set_rollback(True)
            self.stdout.write('DRY-RUN: rolled back.' if options['dry_run'] else 'APPLY: committed.')
        except (ValueError, KeyError, Market.DoesNotExist, User.DoesNotExist) as exc:
            raise CommandError(str(exc)) from exc

    def import_report(self, report, market, collector, actor, reference_date):
        day = date.fromisoformat(report['report_date'])
        date.fromisoformat(reference_date)
        rows = report['rows']
        if report['market'] != market.name:
            raise ValueError('Source market does not match target.')
        if [r['row_number'] for r in rows] != list(range(1, 34)):
            raise ValueError('Expected exactly 33 ordered source rows.')
        total = sum(r['cash_amount'] or 0 for r in rows)
        if total != report['declared_cash_total']:
            raise ValueError('Source total mismatch.')
        canonical = json.dumps(report, ensure_ascii=False, sort_keys=True).encode()
        digest = hashlib.sha256(canonical).hexdigest()
        marker = AuditLog.objects.filter(action=AuditAction.MAINTENANCE_NOTE_ADDED,
                                         entity_type='DailyReportImport', entity_id=str(day)).first()
        if marker and marker.metadata.get('source_sha256') != digest:
            raise ValueError(f'{day}: previously imported source differs.')
        created = skipped = 0
        for row in rows:
            amount = row['cash_amount']
            if row['total_amount'] != amount or row['online_amount'] is not None:
                raise ValueError('Unexpected total or online amount.')
            if amount is None:
                if row['payment_status'] not in ('monthly', 'day_off'):
                    raise ValueError('Missing amount without source status.')
                continue
            if type(amount) is not int or amount <= 0 or row['payment_status'] != 'cash':
                raise ValueError('Invalid cash amount.')
            ref_key = f"report-{reference_date}-row-{row['row_number']}"
            refs = list(Payment.objects.select_related('tenant', 'market_place').filter(
                market=market, business_date=reference_date, idempotency_key=ref_key,
                status=PaymentStatus.CONFIRMED, method=PaymentMethod.CASH))
            if len(refs) != 1:
                raise ValueError(f'{day} row {row["row_number"]}: reference mapping missing/ambiguous.')
            ref = refs[0]
            if ref.collected_by_id != collector.id:
                raise ValueError('Collector does not match source reference.')
            # All known places must belong to the mapped tenant. Special labels
            # 00-00 and the grouped vendor use existing approved reference mapping.
            if row['place_label'] not in (None, '00-00'):
                codes = parse_places(row['place_label'])
                linked = set(RentalContract.objects.filter(tenant=ref.tenant,
                    market_place__code__in=codes).values_list('market_place__code', flat=True))
                if linked != set(codes):
                    raise ValueError(f'{day}: place/tenant reference conflict.')
            key = f"report-{day}-row-{row['row_number']}"
            existing = list(Payment.objects.filter(market=market, idempotency_key=key))
            if existing:
                if len(existing) != 1:
                    raise ValueError('Duplicate payment key.')
                payment = existing[0]
                if (payment.tenant_id, payment.market_place_id, payment.amount_tiyin,
                    payment.business_date, payment.status, payment.method, payment.collected_by_id) != (
                    ref.tenant_id, ref.market_place_id, amount * 100_000,
                    day, PaymentStatus.CONFIRMED, PaymentMethod.CASH, collector.id):
                    raise ValueError(f'{day} row {row["row_number"]}: existing payment differs.')
                skipped += 1
                continue
            if marker:
                raise ValueError(f'{day}: completed import has a missing payment.')
            # Refuse to guess if unrelated cash for the same tenant/place/date exists.
            if Payment.objects.filter(market=market, tenant=ref.tenant,
                    market_place=ref.market_place, business_date=day,
                    method=PaymentMethod.CASH).exists():
                raise ValueError(f'{day}: pre-existing cash requires duplicate review.')
            payment = services.create_payment(tenant=ref.tenant, market_place=ref.market_place,
                amount_tiyin=amount * 100_000, method=PaymentMethod.CASH,
                source=PaymentSource.ADMIN_MANUAL, collected_by=collector, created_by=actor,
                business_date=day, idempotency_key=key,
                note=f"{day} kunlik hisobot ({report['prepared_by']}), {row['row_number']}-qator, "
                     f"joy {row['place_label'] or 'Ҳар-хил'}; {row['trader_name']}")
            services.confirm_payment(payment, actor=actor,
                paid_at=timezone.make_aware(datetime.combine(day, time(12)), timezone.get_default_timezone()),
                audit_metadata={'source': 'daily_report_import', 'source_sha256': digest,
                    'report_date': str(day), 'row_number': row['row_number'],
                    'paid_time_precision': 'date_only_noon_placeholder'})
            created += 1
        payments = Payment.objects.filter(market=market, business_date=day,
            idempotency_key__startswith=f'report-{day}-row-', status=PaymentStatus.CONFIRMED)
        if payments.aggregate(total=Sum('amount_tiyin'))['total'] != total * 100_000:
            raise ValueError('Imported payment total mismatch.')
        if not marker:
            note = MaintenanceNote.objects.create(created_by=actor, category='REPORT_IMPORT',
                body=f'{day} {market.name}: {created} cash receipts, total {total * 1000} UZS. '
                     f'Monthly/day-off rows retained in source and audit; no cash payment created. '
                     f'Contract rates not inferred from receipt amounts. Source SHA256: {digest}')
            audit.record(AuditAction.MAINTENANCE_NOTE_ADDED, actor=actor,
                entity_type='DailyReportImport', entity_id=str(day),
                metadata={'source_sha256': digest, 'maintenance_note_id': note.id,
                    'market_id': market.id, 'collector_id': collector.id,
                    'source_unit': 'thousand-uzs', 'report': report})
        self.stdout.write(f'{day}: new={created}, existing={skipped}, total={total * 1000} UZS')
