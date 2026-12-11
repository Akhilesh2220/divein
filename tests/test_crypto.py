import pytest
from divein.crypto import seal_host, unlock_host

MASTER = "a long test master password"


def test_roundtrip_and_wrong_password(host):
    sealed = seal_host(host, "ssh secret", MASTER)
    assert unlock_host(sealed, MASTER) == "ssh secret"
    assert sealed['password'] == ''
    with pytest.raises(ValueError):
        unlock_host(sealed, "wrong master")


@pytest.mark.parametrize("field,value", [("host", "attacker.invalid"), ("username", "root"), ("port", 2222), ("nickname", "production"), ("ssh_key", "/tmp/key"), ("handshake", "changed")])
def test_destination_tampering_rejected(host, field, value):
    sealed = seal_host(host, "ssh secret", MASTER)
    sealed[field] = value
    with pytest.raises(ValueError):
        unlock_host(sealed, MASTER)


def test_downgraded_version_cannot_bypass_context(host):
    sealed = seal_host(host, "ssh secret", MASTER)
    sealed.update(encryption_version=1, host="attacker.invalid")
    with pytest.raises(ValueError):
        unlock_host(sealed, MASTER)
