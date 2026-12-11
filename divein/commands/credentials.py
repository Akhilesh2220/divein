"""Explicit legacy migration and all-or-nothing master password rotation."""
import typer
from rich.console import Console

print = Console().print
from ..database import load_database, save_database, transaction
from ..crypto import seal_host
from ..session import unlock_with_master, clear_session, remember_master
from ..validation import prompt_master, validate_host


@transaction
def migrate():
    database = load_database()
    changed = False
    for identifier, host in database.items():
        if not host.get("password") and (not host.get("encrypted_password") or host.get("encryption_version", 1) == 2):
            continue
        validate_host(host)
        print(f"Review legacy destination {identifier}: {host['username']}@{host['host']}:{host['port']}", markup=False)
        if not typer.confirm("Is this the intended destination?", default=False):
            raise ValueError("Migration cancelled; database unchanged")
        if host.get("encrypted_password"):
            password, _ = unlock_with_master(host, "Existing master password")
        else:
            password = host["password"]
        new_master = prompt_master("Master password for migrated credential")
        database[identifier] = seal_host(host, password, new_master)
        changed = True
    if changed:
        save_database(database)
        print("[green]Legacy credentials migrated. Review any older external backups for plaintext secrets.[/green]")
    else:
        print("No legacy credentials to migrate.")


@transaction
def rotate():
    database = load_database()
    if any(h.get("password") or (h.get("encrypted_password") and h.get("encryption_version", 1) != 2) for h in database.values()):
        raise ValueError("Run 'divein migrate' before rotating passwords")
    targets = [(key, host) for key, host in database.items() if host.get("encrypted_password")]
    if not targets:
        print("No encrypted credentials to rotate.")
        return
    unlocked = []
    for key, host in targets:
        password, _ = unlock_with_master(host, f"Current master password for host {key}")
        unlocked.append((key, host, password))
    new_master = prompt_master("New master password", force_new=True)
    for key, host, password in unlocked:
        database[key] = seal_host(host, password, new_master)
    save_database(database)
    clear_session()
    remember_master(new_master)
    print("[green]Master password rotated for all encrypted credentials.[/green]")
