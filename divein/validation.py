"""Validation shared by interactive commands and connections."""
import re
import ipaddress
from pathlib import Path
import typer
from .session import current_master, remember_master


def validate_host(host, database=None, identifier=None):
    username = host.get("username", "")
    address = host.get("host", "")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", username):
        raise ValueError("Username must contain letters, digits, underscores, dots or hyphens")
    try:
        ipaddress.ip_address(address)
    except ValueError:
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", address):
            raise ValueError("Enter a hostname or IP address without spaces or SSH options")
    if type(host.get("port")) is not int or not 1 <= host["port"] <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    nickname = host.get("nickname", "")
    reserved = {"add", "list", "show", "update", "delete", "rm", "connect", "migrate", "rotate", "help", "q", "u", "quit", "exit", "del", "lock"}
    if nickname and (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", nickname) or nickname.lower() in reserved):
        raise ValueError("Nickname must start with a letter/underscore and cannot be a command name")
    for key, entry in (database or {}).items():
        if key != identifier and nickname and entry.get("nickname") == nickname:
            raise ValueError("Nickname already exists")
    key_path = host.get("ssh_key")
    if key_path:
        path = Path(key_path).expanduser().absolute()
        if not path.is_file():
            raise ValueError("SSH key file does not exist")
        host["ssh_key"] = str(path)
    return host


def prompt_master(label="Master password", force_new=False):
    cached = current_master()
    if not force_new and cached is not None and len(cached) >= 12:
        return cached
    password = typer.prompt(label, hide_input=True)
    if len(password) < 12:
        raise ValueError("Use a master password of at least 12 characters")
    remember_master(password)
    return password


def find_host(database, identifier):
    if identifier.isdigit() and int(identifier) in database:
        return int(identifier)
    for key, entry in database.items():
        if entry.get("nickname") == identifier or f"{entry['username']}@{entry['host']}" == identifier:
            return key
    raise ValueError("Host not found: " + identifier)
