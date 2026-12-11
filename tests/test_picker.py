from unittest.mock import Mock
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from typer.testing import CliRunner
from divein.picker import filtered_hosts, pick_host
from divein import database, session, utils
from divein.__main__ import app
from divein.commands import list as listing
from divein.crypto import seal_host, unlock_host

MASTER = 'a long test master password'


def drive_picker(hosts, keys):
    with create_pipe_input() as pipe:
        with create_app_session(input=pipe, output=DummyOutput()):
            pipe.send_text(keys)
            return pick_host(hosts)


def test_search_across_fields_and_favorite_sorting(host):
    records = {1: host, 2: dict(host, nickname='production', group='Work', favorite=True),
               3: dict(host, nickname='recent', last_connected=123)}
    assert [key for key, _ in filtered_hosts(records, '')] == [2, 3, 1]
    assert [key for key, _ in filtered_hosts(records, 'work alice')] == [2]
    assert filtered_hosts(records, 'no-such-host') == []


def test_live_search_enter_and_arrow_selection(host):
    records = {1: host, 2: dict(host, nickname='production'), 3: dict(host, nickname='production-two')}
    assert drive_picker(records, 'production\x1b[B\r') == ('connect', 3, 'production')


def test_empty_results_do_not_connect(host):
    assert drive_picker({1: host}, 'missing\r\x11') == ('quit', None, 'missing')


def test_lock_shortcut(host):
    assert drive_picker({1: host}, '\x0c') == ('lock', 1, '')


def test_favorite_shortcut(host):
    assert drive_picker({1: host}, '\x06') == ('favorite', 1, '')


def test_default_command_is_noninteractive_table(host):
    database.save_database({1: host})
    result = CliRunner().invoke(app, [])
    assert result.exit_code == 0, result.output
    assert 'Saved Hosts' in result.output
    assert 'example.invalid' in result.output


def test_noninteractive_empty_state():
    result = CliRunner().invoke(app, [])
    assert result.exit_code == 0
    assert "divein add" in result.output


def test_cancel_edit_preserves_credentials(host):
    database.save_database({1: seal_host(host, 'secret', MASTER)})
    original = database.DB_FILE.read_bytes()
    result = CliRunner().invoke(app, ['update', '1'], input='password\n\n\nother.invalid\n\n\n\nn\n')
    assert result.exit_code == 0, result.output
    assert database.DB_FILE.read_bytes() == original
    assert 'Current master password' not in result.output


def test_group_changes_do_not_invalidate_credentials(host):
    database.save_database({1: seal_host(host, 'secret', MASTER)})
    listing.set_preference(1, 'group', 'Work')
    listing.set_preference(1, 'favorite', True)
    assert unlock_host(database.load_database()[1], MASTER) == 'secret'


def test_successful_direct_connection_records_recent(host, monkeypatch):
    database.save_database({1: host})
    monkeypatch.setattr(utils.subprocess, 'run', Mock(return_value=Mock(returncode=0)))
    assert utils.connect_host('1')
    assert database.load_database()[1]['last_connected'] > 0


def test_key_flow_detects_file_and_skips_password(host, tmp_path, monkeypatch):
    from divein import forms
    key = tmp_path / 'id_ed25519'
    key.write_text('test key placeholder')
    monkeypatch.setattr(forms.Path, 'home', lambda: tmp_path)
    answers = f'key\nkey-host\nalice\nexample.invalid\n22\nWork\n{key}\ny\n'
    result = CliRunner().invoke(app, ['add'], input=answers)
    assert result.exit_code == 0, result.output
    saved = database.load_database()[1]
    assert saved['ssh_key'] == str(key)
    assert not saved.get('encrypted_password')
    assert 'Master password' not in result.output


def test_lock_action_clears_session(host, monkeypatch):
    database.save_database({1: host})
    session.remember_master(MASTER)
    monkeypatch.setattr(listing.sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr(listing.sys.stdout, 'isatty', lambda: True)
    actions = iter([('lock', 1, ''), ('quit', None, '')])
    def pick(*args):
        action = next(actions)
        if action[0] == 'quit':
            assert session.current_master() is None
        return action
    monkeypatch.setattr(listing, 'pick_host', pick)
    listing.list_hosts()
    assert session.current_master() is None
