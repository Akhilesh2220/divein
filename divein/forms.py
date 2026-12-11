"""Focused prompts and readable change summaries for host setup."""
from pathlib import Path
import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text
from .validation import validate_host

console = Console()


def choose_auth(default='password'):
    while True:
        auth = typer.prompt('Authentication (key/password)', default=default).strip().lower()
        if auth in ('key', 'password'):
            return auth
        typer.echo("Choose 'key' or 'password'.")


def choose_key(default=''):
    directory = Path.home() / '.ssh'
    keys = sorted(path for path in directory.glob('*')
                  if path.is_file() and path.name.startswith('id_')
                  and not path.name.endswith(('.pub', '.old', '.bak')))
    if keys:
        console.print('Available key files:')
        for index, path in enumerate(keys, 1):
            console.print(f'  {index}. {path}', markup=False)
    while True:
        value = typer.prompt('SSH key path or number', default=default, show_default=bool(default))
        if value.isdigit() and 1 <= int(value) <= len(keys):
            value = str(keys[int(value) - 1])
        path = Path(value).expanduser().absolute()
        if path.is_file():
            return str(path)
        typer.echo('Key file not found. Enter an existing file path or a listed number.')


def prompt_details(host, database, identifier=None):
    while True:
        for label, field in [('Nickname (- to clear)', 'nickname'), ('Username', 'username'), ('Host/IP', 'host')]:
            value = typer.prompt(label, default=host.get(field, ''), show_default=bool(host.get(field)))
            host[field] = '' if field == 'nickname' and value == '-' else value
        while True:
            host['port'] = typer.prompt('Port', default=host.get('port', 22), type=int)
            if 1 <= host['port'] <= 65535:
                break
            typer.echo('Port must be between 1 and 65535.')
        group = typer.prompt('Group (- to clear)', default=host.get('group', ''), show_default=bool(host.get('group')))
        host['group'] = '' if group == '-' else group
        try:
            validate_host(dict(host, ssh_key=''), database, identifier)
            return host
        except ValueError as exc:
            typer.echo(f'{exc}. Please correct the details.')


def review(host, old=None, password_changed=False):
    table = Table(title='Review changes' if old else 'Review new host')
    table.add_column('Field')
    if old:
        table.add_column('Before')
    table.add_column('After' if old else 'Value')
    def values(record):
        return {'Nickname': record.get('nickname') or '—',
                'Connection': f"{record['username']}@{record['host']}:{record['port']}",
                'Group': record.get('group') or '—',
                'Authentication': ('SSH key: ' + record['ssh_key']) if record.get('ssh_key') else 'Encrypted password'}
    before = values(old) if old else {}
    changes = [(label, value) for label, value in values(host).items() if not old or before[label] != value]
    if old and not changes and not password_changed:
        console.print('No changes to save.')
        return False
    for label, value in changes:
        if not old or before[label] != value:
            row = [Text(label)] + ([Text(before[label])] if old else []) + [Text(value)]
            table.add_row(*row)
    if password_changed:
        table.add_row(*([Text('SSH password'), Text('Hidden'), Text('Replaced')] if old else [Text('SSH password'), Text('Hidden')]))
    console.print(table)
    return typer.confirm('Save these changes?' if old else 'Save this host?', default=True)
