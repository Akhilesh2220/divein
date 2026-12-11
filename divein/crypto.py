"""Versioned encryption that authenticates credentials and their destination."""
import base64
import json
import os
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


def derive_key(master_password: str, salt: bytes = None) -> tuple[bytes, bytes]:
    if not master_password:
        raise ValueError("Master password cannot be empty")
    salt = os.urandom(16) if salt is None else salt
    if len(salt) != 16:
        raise ValueError("Invalid salt")
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=480000)
    return base64.urlsafe_b64encode(kdf.derive(master_password.encode())), salt


def encrypt_password(password: str, master_password: str) -> dict:
    key, salt = derive_key(master_password)
    return {"encrypted_data": Fernet(key).encrypt(password.encode()).decode(), "salt": salt.hex()}


def decrypt_password(encrypted_data: str, salt_hex: str, master_password: str) -> str:
    try:
        key, _ = derive_key(master_password, bytes.fromhex(salt_hex))
        return Fernet(key).decrypt(encrypted_data.encode()).decode()
    except (ValueError, InvalidToken, UnicodeError) as exc:
        raise ValueError("Invalid master password or corrupted credentials") from exc


def host_context(host):
    return {field: host.get(field, "") for field in ("nickname", "username", "host", "port", "ssh_key", "handshake")}


def seal_host(host, password, master_password):
    payload = json.dumps({"version": 2, "context": host_context(host), "password": password}, sort_keys=True)
    encrypted = encrypt_password(payload, master_password)
    return dict(host, password="", encrypted_password=encrypted["encrypted_data"],
                encryption_salt=encrypted["salt"], encryption_version=2)


def unlock_host(host, master_password):
    decrypted = decrypt_password(host["encrypted_password"], host["encryption_salt"], master_password)
    try:
        payload = json.loads(decrypted)
    except json.JSONDecodeError:
        payload = None
    is_payload = isinstance(payload, dict) and payload.get("version") == 2
    if not is_payload:
        if host.get("encryption_version", 1) == 1:
            return decrypted
        raise ValueError("Invalid credential payload")
    if payload.get("context") != host_context(host) or not isinstance(payload.get("password"), str):
        raise ValueError("Credential destination has been modified")
    return payload["password"]
