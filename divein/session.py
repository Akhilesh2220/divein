"""Master passwords remembered only for this running CLI process."""
import typer
from .crypto import unlock_host

_master_passwords = []


def remember_master(password):
    if password in _master_passwords:
        _master_passwords.remove(password)
    _master_passwords.append(password)
    del _master_passwords[:-8]


def clear_session():
    _master_passwords.clear()


def current_master():
    return _master_passwords[-1] if _master_passwords else None


def unlock_with_master(host, label="Master password"):
    for master in reversed(_master_passwords):
        try:
            return unlock_host(host, master), master
        except ValueError:
            continue
    master = typer.prompt(label, hide_input=True)
    password = unlock_host(host, master)
    remember_master(master)
    return password, master
