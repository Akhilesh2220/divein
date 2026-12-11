from unittest.mock import Mock
import pytest
from typer.testing import CliRunner
from divein import session
from divein.crypto import seal_host
from divein.validation import prompt_master
from divein.commands import list as listing
from divein.__main__ import app
from divein import database

MASTER = "a long test master password"


def test_new_master_entered_once(monkeypatch):
    prompt = Mock(return_value=MASTER)
    monkeypatch.setattr(session.typer, "prompt", prompt)
    assert prompt_master() == MASTER
    assert prompt_master() == MASTER
    prompt.assert_called_once_with("Master password", hide_input=True)


def test_verified_master_reused_across_hosts(host, monkeypatch):
    first = seal_host(host, "one", MASTER)
    second = seal_host(dict(host, host="other.invalid"), "two", MASTER)
    prompt = Mock(return_value=MASTER)
    monkeypatch.setattr(session.typer, "prompt", prompt)
    assert session.unlock_with_master(first)[0] == "one"
    assert session.unlock_with_master(second)[0] == "two"
    assert prompt.call_count == 1


def test_different_master_prompts_again(host, monkeypatch):
    first = seal_host(host, "one", MASTER)
    other_master = "a different master password"
    second = seal_host(host, "two", other_master)
    prompt = Mock(side_effect=[MASTER, other_master])
    monkeypatch.setattr(session.typer, "prompt", prompt)
    assert session.unlock_with_master(first)[0] == "one"
    assert session.unlock_with_master(second)[0] == "two"
    assert prompt.call_count == 2


def test_wrong_master_never_cached(host, monkeypatch):
    monkeypatch.setattr(session.typer, "prompt", Mock(return_value="wrong password"))
    with pytest.raises(ValueError):
        session.unlock_with_master(seal_host(host, "secret", MASTER))
    assert session.current_master() is None


def test_cached_master_still_checks_destination(host, monkeypatch):
    sealed = seal_host(host, "secret", MASTER)
    session.remember_master(MASTER)
    sealed["host"] = "attacker.invalid"
    monkeypatch.setattr(session.typer, "prompt", Mock(return_value=MASTER))
    with pytest.raises(ValueError):
        session.unlock_with_master(sealed)


def test_new_rotation_master_not_reused(monkeypatch):
    session.remember_master(MASTER)
    replacement = "replacement master password"
    prompt = Mock(return_value=replacement)
    monkeypatch.setattr(session.typer, "prompt", prompt)
    assert prompt_master("New master password", force_new=True) == replacement
    prompt.assert_called_once()


def test_list_continues_after_connection(host, monkeypatch):
    database.save_database({1: host})
    monkeypatch.setattr(listing.sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr(listing.sys.stdout, 'isatty', lambda: True)
    monkeypatch.setattr(listing, 'pick_host', Mock(side_effect=[('connect', 1, ''), ('connect', 1, ''), ('quit', None, '')]))
    monkeypatch.setattr(listing.typer, 'prompt', Mock(return_value=''))
    connect = Mock(return_value=True)
    monkeypatch.setattr(listing, 'connect_host', connect)
    listing.list_hosts()
    assert [call.args[0] for call in connect.call_args_list] == ['1', '1']


def test_rotation_prompts_current_master_once_for_multiple_hosts(host):
    database.save_database({1: seal_host(host, "one", MASTER), 2: seal_host(dict(host, nickname="two"), "two", MASTER)})
    result = CliRunner().invoke(app, ['rotate'], input=f'{MASTER}\na different long master\n')
    assert result.exit_code == 0, result.output
    assert result.output.count('Current master password for host') == 1
    assert 'Repeat for confirmation' not in result.output


def test_replacing_ssh_password_uses_unlocked_master(host):
    database.save_database({1: seal_host(host, "old password", MASTER)})
    result = CliRunner().invoke(app, ['update', '1'], input=f'password\n\n\n\n\n\nnew password\ny\n{MASTER}\n')
    assert result.exit_code == 0, result.output
    assert result.output.count('master password') == 1
    assert session.unlock_host(database.load_database()[1], MASTER) == 'new password'
