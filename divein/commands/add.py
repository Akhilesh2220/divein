"""Add a host using a focused authentication flow."""
import typer
from rich import print
from ..database import load_database, save_database, get_next_id, transaction
from ..crypto import seal_host
from ..validation import prompt_master
from ..forms import choose_auth, choose_key, prompt_details, review


@transaction
def add_host():
    print('\n[bold cyan]Add SSH host[/bold cyan]')
    auth = choose_auth()
    database = load_database()
    host = prompt_details({'ssh_key': '', 'handshake': ''}, database)
    password = None
    if auth == 'key':
        host['ssh_key'] = choose_key()
    else:
        password = typer.prompt('SSH password', hide_input=True, confirmation_prompt=True)
    if not review(host, password_changed=password is not None):
        print('Nothing saved.')
        return False
    if password is not None:
        host = seal_host(host, password, prompt_master())
    identifier = get_next_id(database)
    database[identifier] = host
    save_database(database)
    print(f'[green]Host added (ID: {identifier}).[/green]')
    return True
