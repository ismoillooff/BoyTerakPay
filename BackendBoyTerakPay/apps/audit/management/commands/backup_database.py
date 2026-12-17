"""Production-safe SQLite snapshot command."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.database_backup import BackupError, create_backup


class Command(BaseCommand):
    help = "SQLite Online Backup API bilan consistent DB snapshot yaratadi."

    def add_arguments(self, parser):
        parser.add_argument("--directory", help="BACKUP_DIR o'rniga backup katalogi")
        parser.add_argument("--retention-days", type=int)
        parser.add_argument(
            "--no-offsite", action="store_true", help="Configured offsite copy'ni o'tkazib yuboradi"
        )

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        if database["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("backup_database faqat SQLite uchun mo'ljallangan.")

        raw_directory = options.get("directory") or settings.BACKUP_DIR
        if not raw_directory:
            raise CommandError("BACKUP_DIR sozlanmagan; backup manzilini aniq bering.")
        retention_days = options.get("retention_days") or settings.BACKUP_RETENTION_DAYS
        offsite_enabled = bool(settings.OFFSITE_BACKUP_ENABLED and not options["no_offsite"])
        raw_offsite = settings.BACKUP_OFFSITE_DIR if offsite_enabled else ""
        if offsite_enabled and not raw_offsite:
            raise CommandError("OFFSITE_BACKUP_ENABLED yoqilgan, lekin BACKUP_OFFSITE_DIR sozlanmagan.")
        if offsite_enabled and settings.BACKUP_OFFSITE_ENCRYPTION != "age":
            raise CommandError("Off-host backup uchun BACKUP_OFFSITE_ENCRYPTION=age majburiy.")
        if offsite_enabled and not settings.BACKUP_AGE_RECIPIENT.strip():
            raise CommandError("OFFSITE_BACKUP_ENABLED yoqilgan, lekin BACKUP_AGE_RECIPIENT sozlanmagan.")

        try:
            result = create_backup(
                source_path=Path(database["NAME"]),
                backup_dir=Path(raw_directory),
                now=timezone.localtime(),
                retention_days=retention_days,
                offsite_dir=Path(raw_offsite) if raw_offsite else None,
                offsite_encryption="age" if offsite_enabled else "none",
                age_recipient=settings.BACKUP_AGE_RECIPIENT,
                age_binary=settings.BACKUP_AGE_BINARY,
            )
        except BackupError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS(
            "BACKUP_OK "
            f"file={result.path.name} size={result.validation.size_bytes} "
            f"sha256={result.validation.sha256} removed={len(result.removed)} "
            f"offsite={'yes' if result.offsite_path else 'not-configured'}"
        ))
