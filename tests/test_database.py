import json
import multiprocessing
import os
import pytest
from divein import database as db


def test_private_permissions_and_backup(host):
    old_umask = os.umask(0o022)
    try:
        db.save_database({1: host})
        db.DB_DIR.chmod(0o755)
        db.DB_FILE.chmod(0o644)
        db.save_database({1: host, 3: dict(host, nickname="other")})
    finally:
        os.umask(old_umask)
    assert db.DB_DIR.stat().st_mode & 0o777 == 0o700
    for path in (db.DB_FILE, db.DB_DIR / "database.json.bak", db.DB_DIR / ".lock"):
        assert path.stat().st_mode & 0o777 == 0o600
    assert json.loads((db.DB_DIR / "database.json.bak").read_text()) == {"1": host}


@pytest.mark.parametrize("content", ['{broken', '[]', '{"1": {}}', '{"1": {"username": "x", "host": "x", "port": 0}}'])
def test_corrupt_database_never_overwritten(content, host):
    db.ensure_db_dir()
    db.DB_FILE.write_text(content)
    with pytest.raises(db.DatabaseError):
        db.load_database()
    with pytest.raises(db.DatabaseError):
        db.save_database({1: host})
    assert db.DB_FILE.read_text() == content


def test_symlink_refused(tmp_path, host):
    target = tmp_path / "victim"
    target.write_text("unchanged")
    db.ensure_db_dir()
    db.DB_FILE.symlink_to(target)
    with pytest.raises(OSError):
        db.save_database({1: host})
    assert target.read_text() == "unchanged"


def test_atomic_failure_preserves_original(host, monkeypatch):
    db.save_database({1: host})
    original = db.DB_FILE.read_bytes()
    original_replace = os.replace
    def fail_replace(source, destination):
        if destination == db.DB_FILE:
            raise OSError("simulated disk failure")
        return original_replace(source, destination)
    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError):
        db.save_database({2: host})
    assert db.DB_FILE.read_bytes() == original
    assert not list(db.DB_DIR.glob('.database-*'))


def _add_host(directory, host):
    from pathlib import Path
    db.DB_DIR = Path(directory)
    db.DB_FILE = db.DB_DIR / "database.json"
    with db.database_lock():
        records = db.load_database()
        records[db.get_next_id(records)] = host
        db.save_database(records)


def test_concurrent_transactions_preserve_updates(host):
    db.save_database({1: host})
    processes = [multiprocessing.Process(target=_add_host, args=(str(db.DB_DIR), host)) for _ in range(4)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=10)
        assert process.exitcode == 0
    assert set(db.load_database()) == {1, 2, 3, 4, 5}


def test_plaintext_not_copied_to_backup(host):
    db.save_database({1: dict(host, password="legacy-secret")})
    db.save_database({1: host})
    assert not (db.DB_DIR / "database.json.bak").exists()


def test_deleted_ids_are_not_reused(host):
    db.save_database({1: host, 7: host})
    db.save_database({1: host})
    assert db.get_next_id(db.load_database()) == 8
    db.save_database({})
    assert db.get_next_id({}) == 8
