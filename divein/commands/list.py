"""Interactive host management with a plain table for redirected output."""
import sys
import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text
from ..database import load_database, save_database, database_lock
from ..utils import connect_host
from ..session import clear_session
from ..picker import pick_host
from .delete import delete_host
from .update import update_host
from .add import add_host

console = Console()


def print_table(database=None):
    database = load_database() if database is None else database
    if not database:
        console.print("No hosts saved yet. Run 'divein add' to add your first host.")
        return False
    table = Table(title='Saved Hosts')
    for label in ('ID', 'Nickname', 'User@Host:Port', 'Group', 'Favorite'):
        table.add_column(label)
    for identifier, host in sorted(database.items()):
        table.add_row(str(identifier), Text(host.get('nickname', '')),
                      Text(f"{host['username']}@{host['host']}:{host['port']}"),
                      Text(host.get('group', '')), '★' if host.get('favorite') else '')
    console.print(table)
    return True


def set_preference(identifier, field, value):
    with database_lock():
        database = load_database()
        if identifier not in database:
            raise ValueError('This host was removed by another DiveIn process')
        database[identifier][field] = value
        save_database(database)


def list_hosts():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print_table()
        return
    query, selected = '', None
    while True:
        database = load_database()
        if not database:
            console.print('\n[bold cyan]Welcome to DiveIn[/bold cyan]\nSave your first SSH host to get started.')
            if not typer.confirm('Add your first host?', default=True):
                return
            add_host()
            continue
        action, selected, query = pick_host(database, query, selected)
        try:
            if action == 'quit':
                clear_session()
                return
            if action == 'lock':
                clear_session()
                continue
            if action == 'add':
                add_host()
            elif action == 'edit':
                update_host(str(selected))
            elif action == 'delete':
                delete_host(str(selected))
            elif action == 'favorite':
                set_preference(selected, 'favorite', not database[selected].get('favorite', False))
                continue
            elif action == 'group':
                group = typer.prompt('Group (type - to clear)', default=database[selected].get('group', ''), show_default=True)
                set_preference(selected, 'group', '' if group == '-' else group)
            elif action == 'connect':
                connect_host(str(selected))
            typer.prompt('Press Enter to return to your hosts', default='', show_default=False)
        except (ValueError, OSError) as exc:
            typer.echo(f'Error: {exc}', err=True)
            typer.prompt('Press Enter to return to your hosts', default='', show_default=False)
