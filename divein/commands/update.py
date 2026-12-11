"""Review host changes before unlocking and saving credentials."""
import typer
from rich import print
from ..database import load_database, save_database, transaction
from ..crypto import seal_host
from ..session import unlock_with_master
from ..validation import prompt_master, find_host
from ..forms import choose_auth, choose_key, prompt_details, review


@transaction
def update_host(identifier: str):
    database = load_database()
    host_id = find_host(database, identifier)
    old = database[host_id]
    print('\n[bold cyan]Edit SSH host[/bold cyan] · Enter keeps the current value')
    auth = choose_auth('key' if old.get('ssh_key') else 'password')
    new = prompt_details(dict(old), database, host_id)
    new['ssh_key'] = choose_key(old.get('ssh_key', '')) if auth == 'key' else ''
    replacement = ''
    if auth == 'password':
        has_password = bool(old.get('encrypted_password') or old.get('password'))
        replacement = typer.prompt('New SSH password (Enter to keep)' if has_password else 'SSH password',
                                   default='' if has_password else None, hide_input=True, show_default=False)
    if not review(new, old, password_changed=bool(replacement)):
        print('Nothing saved.')
        return False
    existing_password, master = old.get('password'), None
    if old.get('encrypted_password'):
        existing_password, master = unlock_with_master(old, 'Current master password')
    for field in ('password', 'encrypted_password', 'encryption_salt', 'encryption_version'):
        new.pop(field, None)
    if auth == 'password':
        password = replacement or existing_password
        if not password:
            raise ValueError('Provide an SSH password or key')
        new = seal_host(new, password, master if master is not None else prompt_master())
    database[host_id] = new
    save_database(database)
    print('[green]Host updated.[/green]')
    return True
