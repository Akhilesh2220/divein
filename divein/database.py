"""Private, locked, atomic storage for SSH hosts (POSIX)."""
import functools
import json
import os
import stat
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

DB_DIR = Path.home() / ".divein"
DB_FILE = DB_DIR / "database.json"
_lock_depth = 0
_mutex = threading.RLock()


class DatabaseError(RuntimeError):
    pass


def ensure_db_dir():
    if DB_DIR.is_symlink():
        raise DatabaseError("Database directory must not be a symlink")
    DB_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if DB_DIR.stat().st_uid != os.getuid():
        raise DatabaseError("Database directory is owned by another user")
    DB_DIR.chmod(0o700)


def _open_private(path, flags):
    fd = os.open(path, flags | os.O_NOFOLLOW, 0o600)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        os.close(fd)
        raise DatabaseError("Storage must be a regular file owned by you")
    os.fchmod(fd, 0o600)
    return fd


@contextmanager
def _process_lock():
    global _lock_depth
    import fcntl
    ensure_db_dir()
    if _lock_depth:
        yield
        return
    fd = _open_private(DB_DIR / ".lock", os.O_CREAT | os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _lock_depth += 1
        try:
            yield
        finally:
            _lock_depth -= 1
    finally:
        os.close(fd)


@contextmanager
def database_lock():
    with _mutex:
        with _process_lock():
            yield


def transaction(func):
    @functools.wraps(func)
    def wrapped(*args, **kwargs):
        with database_lock():
            return func(*args, **kwargs)
    return wrapped


def _validate(data):
    if not isinstance(data, dict):
        raise DatabaseError("Database must contain an object")
    result = {}
    for key, host in data.items():
        if not str(key).isdigit() or int(key) < 1 or not isinstance(host, dict):
            raise DatabaseError("Invalid host record")
        if int(key) in result:
            raise DatabaseError("Duplicate host ID")
        for field in ("host", "username"):
            if not isinstance(host.get(field), str) or not host[field]:
                raise DatabaseError("Missing host or username")
        if type(host.get("port")) is not int or not 1 <= host["port"] <= 65535:
            raise DatabaseError("Invalid port")
        for field in ("nickname", "ssh_key", "handshake", "password", "encrypted_password", "encryption_salt"):
            if host.get(field) is not None and not isinstance(host[field], str):
                raise DatabaseError("Invalid field: " + field)
        if bool(host.get("encrypted_password")) != bool(host.get("encryption_salt")):
            raise DatabaseError("Incomplete encrypted credential")
        if host.get("encryption_version", 1) not in (1, 2):
            raise DatabaseError("Unsupported credential version")
        if not isinstance(host.get("group", ""), str) or type(host.get("favorite", False)) is not bool:
            raise DatabaseError("Invalid host display preferences")
        recent = host.get("last_connected", 0)
        if type(recent) not in (int, float) or not 0 <= recent < 1e15:
            raise DatabaseError("Invalid connection timestamp")
        result[int(key)] = host
    return result


def load_database():
    with database_lock():
        try:
            fd = _open_private(DB_FILE, os.O_RDONLY)
        except FileNotFoundError:
            return {}
        try:
            with os.fdopen(fd, "r", encoding="utf-8") as stream:
                return _validate(json.load(stream))
        except (ValueError, TypeError) as exc:
            raise DatabaseError("Database is invalid; restore a backup before making changes") from exc


def _atomic_write(path, content):
    fd, name = tempfile.mkstemp(prefix=".database-", dir=DB_DIR)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_symlink():
            raise DatabaseError("Storage must not be a symlink")
        os.replace(name, path)
        directory_fd = os.open(DB_DIR, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def save_database(data):
    with database_lock():
        validated = _validate(data)
        old = load_database()  # Refuse to overwrite unreadable/corrupt storage.
        next_id = max(_read_next_id(), max(old, default=0) + 1, max(validated, default=0) + 1)
        _atomic_write(DB_DIR / "next-id", str(next_id).encode())
        if old and not any(h.get("password") for h in old.values()):
            _atomic_write(DB_DIR / "database.json.bak", json.dumps(old, indent=2).encode())
        _atomic_write(DB_FILE, json.dumps(validated, indent=2).encode())
        return True


def _read_next_id():
    try:
        fd = _open_private(DB_DIR / "next-id", os.O_RDONLY)
    except FileNotFoundError:
        return 1
    with os.fdopen(fd, "r", encoding="utf-8") as stream:
        value = stream.read()
    if not value.isdigit() or int(value) < 1:
        raise DatabaseError("Invalid host ID counter")
    return int(value)


def get_next_id(database):
    with database_lock():
        return max(_read_next_id(), max(database, default=0) + 1)


def get_database_path():
    return str(DB_FILE)
