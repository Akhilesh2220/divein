"""SSH connections using normal OpenSSH host verification."""
import subprocess
import time
import typer
from rich.console import Console

print = Console().print
from .database import load_database, save_database, database_lock, DatabaseError
from .session import unlock_with_master
from .validation import find_host, validate_host


def connect_host(identifier):
    database = load_database()
    try:
        host_id = find_host(database, identifier)
        host = database[host_id]
        # Validate a copy: normalized paths must not alter authenticated metadata.
        validated = validate_host(dict(host))
        if host.get("password") or (host.get("encrypted_password") and host.get("encryption_version", 1) != 2):
            raise ValueError("Legacy credential: run 'divein migrate' and review the saved destination first")
        password = None
        if host.get("encrypted_password") and not host.get("ssh_key"):
            password, _ = unlock_with_master(host)
        display = host.get("nickname") or host['host']
        print(f"Connecting to {display} · {host['username']}@{host['host']}:{host['port']}", markup=False)
        command = ["ssh", "-o", "StrictHostKeyChecking=ask"]
        if validated.get("ssh_key"):
            command.extend(["-i", validated["ssh_key"]])
        command.extend(["-p", str(host["port"]), "-l", host["username"], "--", host["host"]])
        if password is None:
            result = subprocess.run(command)
            if result.returncode:
                print("SSH failed. Check the message above for host-key, network, or authentication details.", markup=False)
            else:
                print("Connection closed.")
            if result.returncode == 0:
                _record_connection(host_id, host)
            return result.returncode == 0
        command[1:1] = ["-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1"]
        success = _password_session(command, password)
        if success:
            _record_connection(host_id, host)
        return success
    except (ValueError, OSError) as exc:
        print(str(exc), markup=False)
        return False


def _password_session(command, password):
    import pexpect
    import shutil
    child = None
    try:
        child = pexpect.spawn(command[0], command[1:], encoding="utf-8", codec_errors="replace")
        size = shutil.get_terminal_size()
        child.setwinsize(size.lines, size.columns)
        # A known-hosts confirmation belongs to the user; never automatically say yes.
        while True:
            index = child.expect([r"(?i)password:", r"(?i)are you sure you want to continue connecting[^\r\n]*\?", pexpect.EOF, pexpect.TIMEOUT], timeout=30)
            if index == 0:
                child.sendline(password)
                child.interact()
                break
            if index == 1:
                print(child.before + child.after, markup=False)
                if not typer.confirm("Trust this SSH host key? Verify its fingerprint first", default=False):
                    return False
                child.sendline("yes")
                continue
            if index == 2:
                print(child.before or "SSH connection closed.", markup=False)
                break
            print("SSH timed out waiting for authentication.")
            return False
        child.close()
        success = child.exitstatus == 0 and child.signalstatus is None
        print("Connection closed." if success else "SSH failed. Check the SSH output above for details.")
        return success
    except (pexpect.ExceptionPexpect, OSError) as exc:
        print(f"SSH connection failed: {exc}", markup=False)
        return False
    finally:
        if child is not None and child.isalive():
            child.close(force=True)


def _record_connection(identifier, connected_host):
    try:
        with database_lock():
            database = load_database()
            current = database.get(identifier)
            if current is not None and all(current.get(field) == connected_host.get(field) for field in ('username', 'host', 'port')):
                current['last_connected'] = time.time()
                save_database(database)
    except (DatabaseError, OSError) as exc:
        print(f'Connected successfully, but could not update recent hosts: {exc}', markup=False)
