import sys
from unittest.mock import Mock
import pytest
from typer.testing import CliRunner
from divein import __main__ as cli, database as db, utils
from divein.commands import delete, show
from divein.crypto import encrypt_password, seal_host, unlock_host
from divein.validation import validate_host

runner = CliRunner()
MASTER = "a long test master password"


def test_update_routing(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['divein', 'update', '1'])
    called = Mock(registered_commands=cli.app.registered_commands)
    monkeypatch.setattr(cli, 'app', called)
    cli.main()
    assert sys.argv == ['divein', 'update', '1']
    called.assert_called_once()


def test_stable_ids_after_deletion(host, monkeypatch):
    db.save_database({1: host, 3: dict(host, nickname="three")})
    monkeypatch.setattr(delete.typer, 'confirm', lambda *a, **kw: True)
    assert delete.delete_host('1')
    assert set(db.load_database()) == {3}
    assert delete.parse_identifiers('1-99999999999999999999', db.load_database()) == {3}


def test_plaintext_never_displayed(host, capsys):
    db.save_database({1: dict(host, password="DO_NOT_DISPLAY_ME")})
    show.show_hosts('1')
    assert 'DO_NOT_DISPLAY_ME' not in capsys.readouterr().out


def test_ssh_verification_and_failure(host, monkeypatch):
    db.save_database({1: host})
    run = Mock(return_value=Mock(returncode=255))
    monkeypatch.setattr(utils.subprocess, 'run', run)
    assert not utils.connect_host('1')
    command = run.call_args.args[0]
    assert 'StrictHostKeyChecking=ask' in command
    assert 'StrictHostKeyChecking=no' not in command
    assert 'UserKnownHostsFile=/dev/null' not in command
    assert command[-2:] == ['--', host['host']]


def test_connect_failure_exit_code(monkeypatch):
    monkeypatch.setattr(cli, 'connect_host', lambda x: False)
    assert runner.invoke(cli.app, ['connect', '1']).exit_code == 1


def test_legacy_connection_requires_migration(host, monkeypatch):
    db.save_database({1: dict(host, password="legacy")})
    run = Mock()
    monkeypatch.setattr(utils.subprocess, 'run', run)
    assert not utils.connect_host('1')
    run.assert_not_called()


@pytest.mark.parametrize('changes', [dict(port=0), dict(port=65536), dict(host='-oProxyCommand=x'), dict(host='host name'), dict(username='-root'), dict(nickname='update'), dict(ssh_key='/nonexistent/key')])
def test_invalid_input_rejected(host, changes):
    with pytest.raises(ValueError):
        validate_host(dict(host, **changes))


def test_duplicate_nickname(host):
    with pytest.raises(ValueError):
        validate_host(dict(host), {1: host})


@pytest.mark.parametrize('encrypted', [False, True])
def test_migration(host, encrypted):
    legacy = dict(host, password='ssh secret')
    if encrypted:
        token = encrypt_password('ssh secret', MASTER)
        legacy = dict(host, encrypted_password=token['encrypted_data'], encryption_salt=token['salt'])
    db.save_database({1: legacy})
    answers = 'y\n' + (MASTER + '\n' if encrypted else '') + MASTER + '\n'
    result = runner.invoke(cli.app, ['migrate'], input=answers)
    assert result.exit_code == 0, result.output
    saved = db.load_database()[1]
    assert saved['encryption_version'] == 2
    assert unlock_host(saved, MASTER) == 'ssh secret'


def test_rotation(host):
    db.save_database({1: seal_host(host, 'ssh secret', MASTER)})
    new_master = 'another long master password'
    result = runner.invoke(cli.app, ['rotate'], input=f'{MASTER}\n{new_master}\n')
    assert result.exit_code == 0, result.output
    saved = db.load_database()[1]
    assert unlock_host(saved, new_master) == 'ssh secret'
    with pytest.raises(ValueError):
        unlock_host(saved, MASTER)


def test_rotation_failure_leaves_database_unchanged(host):
    db.save_database({1: seal_host(host, 'ssh secret', MASTER)})
    before = db.DB_FILE.read_bytes()
    result = runner.invoke(cli.app, ['rotate'], input='wrong password\n')
    assert result.exit_code != 0
    assert before == db.DB_FILE.read_bytes()


def test_add_and_update_rebind_credentials(host):
    answers = f'password\nnew-host\nalice\nexample.invalid\n22\n\nssh secret\nssh secret\ny\n{MASTER}\n'
    result = runner.invoke(cli.app, ['add'], input=answers)
    assert result.exit_code == 0, (result.output, result.exception)
    saved = db.load_database()[1]
    assert unlock_host(saved, MASTER) == 'ssh secret'
    from divein.session import clear_session
    clear_session()
    answers = f'password\n\n\nnew.example.invalid\n\n\n\ny\n{MASTER}\n'
    result = runner.invoke(cli.app, ['update', '1'], input=answers)
    assert result.exit_code == 0, (result.output, result.exception)
    saved = db.load_database()[1]
    assert saved['host'] == 'new.example.invalid'
    assert unlock_host(saved, MASTER) == 'ssh secret'


def test_update_wrong_master_leaves_original(host):
    db.save_database({1: seal_host(host, 'ssh secret', MASTER)})
    before = db.DB_FILE.read_bytes()
    result = runner.invoke(cli.app, ['update', '1'], input='password\n\n\nattacker.invalid\n\n\n\ny\nwrong master\n')
    assert result.exit_code != 0
    assert db.DB_FILE.read_bytes() == before


@pytest.mark.parametrize('address', ['::1', '2001:db8::1', 'fe80::1%eth0', '127.0.0.1', 'my-server.example'])
def test_valid_addresses(host, address):
    validate_host(dict(host, host=address))


def test_known_commands_not_rewritten(monkeypatch):
    app = cli.app
    called = Mock(registered_commands=app.registered_commands)
    monkeypatch.setattr(cli, 'app', called)
    for command in app.registered_commands:
        monkeypatch.setattr(sys, 'argv', ['divein', command.name])
        cli.main()
        assert sys.argv == ['divein', command.name]


def test_shortcut_is_rewritten(monkeypatch):
    called = Mock(registered_commands=cli.app.registered_commands)
    monkeypatch.setattr(cli, 'app', called)
    monkeypatch.setattr(sys, 'argv', ['divein', 'production'])
    cli.main()
    assert sys.argv == ['divein', 'connect', 'production']
