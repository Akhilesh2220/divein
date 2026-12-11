import pytest
from divein import database
from divein.session import clear_session


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    clear_session()
    monkeypatch.setattr(database, "DB_DIR", tmp_path / ".divein")
    monkeypatch.setattr(database, "DB_FILE", database.DB_DIR / "database.json")


@pytest.fixture
def host():
    return {"nickname": "test", "username": "alice", "host": "example.invalid", "port": 22, "ssh_key": "", "handshake": ""}
