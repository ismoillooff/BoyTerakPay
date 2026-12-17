"""WAL-safe SQLite backup, validation, checksum and retention helpers."""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator


BACKUP_PREFIX = "boyterakpay-"
BACKUP_PATTERN = re.compile(
    r"^boyterakpay-(?P<timestamp>\d{8}T\d{6}[+-]\d{4})\.sqlite3$"
)
CRITICAL_TABLES = frozenset(
    {"django_migrations", "billing_daily_charge", "payments_payment"}
)


class BackupError(RuntimeError):
    """Backup yaratish yoki tekshirish xavfsiz yakunlanmadi."""


@dataclass(frozen=True)
class BackupValidation:
    size_bytes: int
    sha256: str
    tables: frozenset[str]


@dataclass(frozen=True)
class BackupResult:
    path: Path
    checksum_path: Path
    validation: BackupValidation
    removed: tuple[Path, ...]
    offsite_path: Path | None = None


def backup_filename(now: datetime) -> str:
    """Timezone-aware va sekundgacha deterministik snapshot nomi."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise BackupError("Backup timestamp timezone-aware bo'lishi kerak.")
    return f"{BACKUP_PREFIX}{now.strftime('%Y%m%dT%H%M%S%z')}.sqlite3"


def ensure_private_directory(path: Path) -> Path:
    path = path.expanduser().resolve()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.is_dir():
        raise BackupError(f"Backup manzili katalog emas: {path}")
    os.chmod(path, 0o700)
    return path


@contextmanager
def backup_lock(directory: Path) -> Iterator[None]:
    """Manual va scheduled backup bir vaqtda ishlamasligini ta'minlaydi."""
    lock_path = directory / ".boyterakpay-backup.lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BackupError("Boshqa backup jarayoni hozir ishlamoqda.") from exc
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def validate_database(
    path: Path, *, required_tables: frozenset[str] = CRITICAL_TABLES
) -> BackupValidation:
    """DBni read-only ochib integrity va muhim jadvallarni tekshiradi."""
    path = path.resolve()
    if not path.is_file() or path.stat().st_size <= 0:
        raise BackupError(f"Backup mavjud emas yoki bo'sh: {path}")

    connection = None
    try:
        # Snapshot yopilgan standalone fayl: `immutable=1` validationning
        # o'zi backup katalogida `-wal`/`-shm` sidecar yaratmasligini hamda
        # birorta bayt yozmasligini kafolatlaydi.
        connection = sqlite3.connect(
            f"file:{path}?mode=ro&immutable=1", uri=True
        )
        integrity_rows = connection.execute("PRAGMA integrity_check").fetchall()
        if integrity_rows != [("ok",)]:
            raise BackupError("SQLite integrity_check muvaffaqiyatsiz.")
        tables = frozenset(
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        )
    except sqlite3.Error as exc:
        raise BackupError("SQLite backup ochilmadi yoki buzilgan.") from exc
    finally:
        if connection is not None:
            connection.close()

    missing = sorted(required_tables - tables)
    if missing:
        raise BackupError("Backupda muhim jadvallar yo'q: " + ", ".join(missing))
    return BackupValidation(path.stat().st_size, sha256_file(path), tables)


def write_checksum(path: Path, checksum: str) -> Path:
    checksum_path = path.with_name(path.name + ".sha256")
    temporary = checksum_path.with_name(f".{checksum_path.name}.tmp")
    try:
        with temporary.open("x", encoding="ascii") as output:
            os.chmod(temporary, 0o600)
            output.write(f"{checksum}  {path.name}\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, checksum_path)
        _fsync_directory(checksum_path.parent)
    finally:
        temporary.unlink(missing_ok=True)
    return checksum_path


def verify_checksum(path: Path) -> bool:
    checksum_path = path.with_name(path.name + ".sha256")
    try:
        expected, filename = checksum_path.read_text(encoding="ascii").strip().split()
    except (FileNotFoundError, OSError, ValueError) as exc:
        raise BackupError("Checksum sidecar mavjud emas yoki noto'g'ri.") from exc
    if filename != path.name or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise BackupError("Checksum sidecar formati noto'g'ri.")
    if sha256_file(path) != expected:
        raise BackupError("Backup SHA-256 checksum mos emas.")
    return True


def _snapshot(source_path: Path, temporary_path: Path) -> None:
    """SQLite Online Backup API faol WAL writerlar bilan consistent nusxa oladi."""
    source = destination = None
    try:
        source = sqlite3.connect(
            f"file:{source_path.resolve()}?mode=ro", uri=True, timeout=30
        )
        destination = sqlite3.connect(temporary_path)
        source.backup(destination, pages=256, sleep=0.05)
        destination.commit()
    except sqlite3.Error as exc:
        raise BackupError("SQLite Online Backup API snapshot yarata olmadi.") from exc
    finally:
        if destination is not None:
            destination.close()
        if source is not None:
            source.close()


def _remove_sqlite_sidecars(path: Path) -> None:
    """Faqat aynan shu temporary SQLite faylining WAL/SHM sidecarlarini o'chiradi."""
    for suffix in ("-wal", "-shm"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)


def recognized_backup_time(path: Path) -> datetime | None:
    match = BACKUP_PATTERN.fullmatch(path.name)
    if match is None:
        return None
    try:
        return datetime.strptime(match.group("timestamp"), "%Y%m%dT%H%M%S%z")
    except ValueError:
        return None


def apply_retention(directory: Path, *, now: datetime, retention_days: int) -> tuple[Path, ...]:
    if retention_days < 1:
        raise BackupError("BACKUP_RETENTION_DAYS kamida 1 bo'lishi kerak.")
    cutoff = now - timedelta(days=retention_days)
    removed: list[Path] = []
    for candidate in directory.iterdir():
        created_at = recognized_backup_time(candidate)
        if created_at is None or created_at >= cutoff:
            continue
        candidate.unlink()
        removed.append(candidate)
        sidecar = candidate.with_name(candidate.name + ".sha256")
        if sidecar.is_file():
            sidecar.unlink()
            removed.append(sidecar)
    return tuple(removed)


def copy_offsite(path: Path, destination: Path) -> Path:
    destination = ensure_private_directory(destination)
    final = destination / path.name
    if final.exists():
        raise BackupError(f"Off-host backup nomi allaqachon mavjud: {final.name}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=destination
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(path, temporary)
        os.chmod(temporary, 0o600)
        os.replace(temporary, final)
        _fsync_directory(destination)
        validation = validate_database(final)
        write_checksum(final, validation.sha256)
    finally:
        temporary.unlink(missing_ok=True)
    return final


def copy_offsite_encrypted(
    path: Path,
    destination: Path,
    *,
    recipient: str,
    age_binary: str = "age",
) -> Path:
    """Encrypt with the established age CLI, then atomically publish.

    Only the public recipient is configuration; no decryption secret is needed
    on the application host.  The plaintext snapshot remains in the protected
    local backup directory and is never copied to the off-host mount.
    """
    recipient = recipient.strip()
    if not recipient:
        raise BackupError("BACKUP_AGE_RECIPIENT sozlanmagan.")
    if not age_binary.strip():
        raise BackupError("BACKUP_AGE_BINARY sozlanmagan.")
    destination = ensure_private_directory(destination)
    final = destination / f"{path.name}.age"
    if final.exists() or final.with_name(final.name + ".sha256").exists():
        raise BackupError(f"Off-host backup nomi allaqachon mavjud: {final.name}")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{final.name}.", suffix=".tmp", dir=destination
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        completed = subprocess.run(
            [age_binary, "--encrypt", "--recipient", recipient, "--output", str(temporary), str(path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=900,
        )
        if completed.returncode != 0 or not temporary.is_file() or temporary.stat().st_size <= 0:
            raise BackupError("Off-host backup age bilan shifrlanmadi.")
        os.chmod(temporary, 0o600)
        os.replace(temporary, final)
        _fsync_directory(destination)
        write_checksum(final, sha256_file(final))
    except (OSError, subprocess.SubprocessError) as exc:
        raise BackupError("age shifrlash vositasi ishga tushmadi.") from exc
    finally:
        temporary.unlink(missing_ok=True)
    return final


def create_backup(
    *,
    source_path: Path,
    backup_dir: Path,
    now: datetime,
    retention_days: int,
    offsite_dir: Path | None = None,
    offsite_encryption: str = "none",
    age_recipient: str = "",
    age_binary: str = "age",
) -> BackupResult:
    source_path = source_path.expanduser().resolve()
    if not source_path.is_file():
        raise BackupError(f"SQLite manba topilmadi: {source_path}")
    backup_dir = ensure_private_directory(backup_dir)
    filename = backup_filename(now)
    final = backup_dir / filename
    if final.exists() or final.with_name(final.name + ".sha256").exists():
        raise BackupError(f"Backup nomi allaqachon mavjud: {filename}")

    with backup_lock(backup_dir):
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{filename}.", suffix=".tmp", dir=backup_dir
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            temporary.unlink()
            _snapshot(source_path, temporary)
            os.chmod(temporary, 0o600)
            validation = validate_database(temporary)
            os.replace(temporary, final)
            _fsync_directory(backup_dir)
            checksum_path = write_checksum(final, validation.sha256)
        finally:
            temporary.unlink(missing_ok=True)
            _remove_sqlite_sidecars(temporary)

        if offsite_dir and offsite_encryption == "age":
            offsite_path = copy_offsite_encrypted(
                final, offsite_dir, recipient=age_recipient, age_binary=age_binary
            )
        elif offsite_dir and offsite_encryption == "none":
            offsite_path = copy_offsite(final, offsite_dir)
        elif offsite_dir:
            raise BackupError("BACKUP_OFFSITE_ENCRYPTION faqat 'age' bo'lishi mumkin.")
        else:
            offsite_path = None
        removed = apply_retention(
            backup_dir, now=now, retention_days=retention_days
        )
        return BackupResult(
            path=final,
            checksum_path=checksum_path,
            validation=validation,
            removed=removed,
            offsite_path=offsite_path,
        )


def latest_backup(directory: Path) -> tuple[Path, datetime] | None:
    if not directory.is_dir():
        return None
    rows = [
        (candidate, created_at)
        for candidate in directory.iterdir()
        if (created_at := recognized_backup_time(candidate)) is not None
    ]
    return max(rows, key=lambda item: item[1]) if rows else None
