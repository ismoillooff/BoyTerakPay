from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from core.database_backup import (
    BackupError,
    _remove_sqlite_sidecars,
    apply_retention,
    backup_filename,
    create_backup,
    copy_offsite_encrypted,
    validate_database,
    verify_checksum,
)


UTC = timezone.utc
NOW = datetime(2026, 9, 15, 12, 0, 0, tzinfo=UTC)


def make_database(path: Path) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE django_migrations (id INTEGER PRIMARY KEY)")
        connection.execute("CREATE TABLE billing_daily_charge (id INTEGER PRIMARY KEY)")
        connection.execute("CREATE TABLE payments_payment (id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO payments_payment DEFAULT VALUES")


def test_backup_filename_requires_timezone_and_is_deterministic():
    assert backup_filename(NOW) == "boyterakpay-20260915T120000+0000.sqlite3"
    with pytest.raises(BackupError, match="timezone-aware"):
        backup_filename(datetime(2026, 9, 15, 12, 0, 0))


def test_actual_sqlite_backup_checksum_integrity_and_permissions(tmp_path):
    source = tmp_path / "source.sqlite3"
    make_database(source)

    result = create_backup(
        source_path=source,
        backup_dir=tmp_path / "missing" / "backups",
        now=NOW,
        retention_days=30,
    )

    assert result.path.is_file()
    assert result.checksum_path.is_file()
    assert result.validation.size_bytes > 0
    assert verify_checksum(result.path) is True
    assert validate_database(result.path).sha256 == result.validation.sha256
    assert result.path.stat().st_mode & 0o777 == 0o600
    assert result.path.parent.stat().st_mode & 0o777 == 0o700
    assert not result.path.with_name(result.path.name + "-wal").exists()
    assert not result.path.with_name(result.path.name + "-shm").exists()
    with sqlite3.connect(f"file:{result.path}?mode=ro", uri=True) as restored:
        assert restored.execute("SELECT COUNT(*) FROM payments_payment").fetchone() == (1,)


def test_backup_is_consistent_while_wal_writer_is_active(tmp_path):
    source = tmp_path / "live.sqlite3"
    make_database(source)
    started = threading.Event()
    stop = threading.Event()

    def write_rows():
        with sqlite3.connect(source, timeout=10) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            started.set()
            value = 0
            while not stop.is_set():
                connection.execute("INSERT INTO payments_payment DEFAULT VALUES")
                connection.commit()
                value += 1
                if value >= 100:
                    stop.wait(0.002)

    writer = threading.Thread(target=write_rows, daemon=True)
    writer.start()
    assert started.wait(timeout=2)
    try:
        result = create_backup(
            source_path=source,
            backup_dir=tmp_path / "backups",
            now=NOW,
            retention_days=30,
        )
    finally:
        stop.set()
        writer.join(timeout=3)

    assert validate_database(result.path).size_bytes > 0


def test_retention_only_removes_recognized_old_backups(tmp_path):
    old = tmp_path / backup_filename(NOW - timedelta(days=31))
    old.write_bytes(b"old")
    old_checksum = old.with_name(old.name + ".sha256")
    old_checksum.write_text("old", encoding="ascii")
    recent = tmp_path / backup_filename(NOW - timedelta(days=2))
    recent.write_bytes(b"recent")
    unrelated = tmp_path / "customer-data.sqlite3"
    unrelated.write_bytes(b"must stay")

    removed = apply_retention(tmp_path, now=NOW, retention_days=30)

    assert set(removed) == {old, old_checksum}
    assert recent.exists()
    assert unrelated.exists()


def test_retention_rejects_unsafe_value(tmp_path):
    with pytest.raises(BackupError, match="kamida 1"):
        apply_retention(tmp_path, now=NOW, retention_days=0)


def test_temporary_sidecar_cleanup_is_exact(tmp_path):
    temporary = tmp_path / ".boyterakpay-snapshot.tmp"
    wal = tmp_path / ".boyterakpay-snapshot.tmp-wal"
    shm = tmp_path / ".boyterakpay-snapshot.tmp-shm"
    unrelated = tmp_path / "customer.sqlite3-wal"
    for candidate in (wal, shm, unrelated):
        candidate.write_bytes(b"temporary")

    _remove_sqlite_sidecars(temporary)

    assert not wal.exists()
    assert not shm.exists()
    assert unrelated.exists()


def test_corrupt_backup_and_checksum_fail_loudly(tmp_path):
    broken = tmp_path / backup_filename(NOW)
    broken.write_bytes(b"not sqlite")
    with pytest.raises(BackupError, match="buzilgan"):
        validate_database(broken)

    source = tmp_path / "source.sqlite3"
    make_database(source)
    result = create_backup(
        source_path=source,
        backup_dir=tmp_path / "backups",
        now=NOW,
        retention_days=30,
    )
    with result.path.open("ab") as output:
        output.write(b"tampered")
    with pytest.raises(BackupError, match="checksum mos emas"):
        verify_checksum(result.path)


def test_command_requires_explicit_backup_directory(settings):
    settings.BACKUP_DIR = ""
    with pytest.raises(CommandError, match="BACKUP_DIR sozlanmagan"):
        call_command("backup_database")


def test_command_creates_real_backup(settings, tmp_path, capsys):
    source = tmp_path / "source.sqlite3"
    make_database(source)
    settings.DATABASES["default"]["NAME"] = source
    settings.BACKUP_DIR = str(tmp_path / "backups")
    settings.BACKUP_OFFSITE_DIR = ""
    settings.OFFSITE_BACKUP_ENABLED = False

    call_command("backup_database")

    output = capsys.readouterr().out
    assert "BACKUP_OK" in output
    backups = list((tmp_path / "backups").glob("boyterakpay-*.sqlite3"))
    assert len(backups) == 1
    assert verify_checksum(backups[0])


def test_age_offsite_copy_never_publishes_plaintext(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    source.write_bytes(b"sensitive database bytes")

    def fake_run(arguments, **kwargs):
        output = Path(arguments[arguments.index("--output") + 1])
        output.write_bytes(b"age-encrypted-payload")
        return type("Completed", (), {"returncode": 0})()

    monkeypatch.setattr("core.database_backup.subprocess.run", fake_run)
    final = copy_offsite_encrypted(
        source,
        tmp_path / "remote",
        recipient="age1testrecipient",
    )

    assert final.name == "source.sqlite3.age"
    assert final.read_bytes() == b"age-encrypted-payload"
    assert b"sensitive database bytes" not in final.read_bytes()
    assert verify_checksum(final)


def test_offsite_failure_keeps_healthy_local_backup(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    make_database(source)

    def failed_run(*args, **kwargs):
        return type("Completed", (), {"returncode": 1})()

    monkeypatch.setattr("core.database_backup.subprocess.run", failed_run)
    backup_dir = tmp_path / "backups"
    with pytest.raises(BackupError, match="shifrlanmadi"):
        create_backup(
            source_path=source,
            backup_dir=backup_dir,
            now=NOW,
            retention_days=30,
            offsite_dir=tmp_path / "remote",
            offsite_encryption="age",
            age_recipient="age1testrecipient",
        )
    local = next(backup_dir.glob("boyterakpay-*.sqlite3"))
    assert verify_checksum(local)
    assert validate_database(local).size_bytes > 0
