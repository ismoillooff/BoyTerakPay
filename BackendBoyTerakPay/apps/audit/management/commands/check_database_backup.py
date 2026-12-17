"""Latest backup freshness/checksum/integrity read-only check."""

from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.database_backup import (
    BackupError,
    latest_backup,
    validate_database,
    verify_checksum,
)


class Command(BaseCommand):
    help = "Eng yangi backup freshness, checksum va integrity holatini tekshiradi."

    def add_arguments(self, parser):
        parser.add_argument("--directory", help="BACKUP_DIR o'rniga backup katalogi")
        parser.add_argument("--max-age-hours", type=int)

    def handle(self, *args, **options):
        raw_directory = options.get("directory") or settings.BACKUP_DIR
        if not raw_directory:
            raise CommandError("BACKUP_DIR sozlanmagan.")
        max_age = options.get("max_age_hours") or settings.BACKUP_MAX_AGE_HOURS
        if max_age < 1:
            raise CommandError("--max-age-hours kamida 1 bo'lishi kerak.")

        row = latest_backup(Path(raw_directory).expanduser().resolve())
        if row is None:
            raise CommandError("Tanlangan katalogda BoyTerakPay backup topilmadi.")
        path, created_at = row
        now = timezone.localtime()
        if created_at < now - timedelta(hours=max_age):
            raise CommandError(
                f"Eng yangi backup eskirgan: {path.name}; limit={max_age}h."
            )
        try:
            verify_checksum(path)
            validation = validate_database(path)
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        age_seconds = max(0, int((now - created_at).total_seconds()))
        self.stdout.write(self.style.SUCCESS(
            "BACKUP_HEALTHY "
            f"file={path.name} age_seconds={age_seconds} "
            f"size={validation.size_bytes} sha256={validation.sha256}"
        ))
