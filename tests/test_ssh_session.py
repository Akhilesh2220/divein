from unittest.mock import Mock
import pytest
import pexpect
from divein import utils


def child_for(monkeypatch, events, exitstatus=0):
    child = Mock()
    child.expect.side_effect = events
    child.before = 'SHA256:test fingerprint'
    child.after = 'Are you sure you want to continue connecting (yes/no/[fingerprint])?'
    child.exitstatus = exitstatus
    child.signalstatus = None
    child.isalive.return_value = False
    monkeypatch.setattr(pexpect, 'spawn', Mock(return_value=child))
    return child


def test_rejected_host_key_receives_no_password(monkeypatch):
    child = child_for(monkeypatch, [1])
    child.isalive.return_value = True
    monkeypatch.setattr(utils.typer, 'confirm', lambda *a, **kw: False)
    assert not utils._password_session(['ssh', 'example.invalid'], 'SECRET')
    child.sendline.assert_not_called()
    child.close.assert_called_with(force=True)


def test_accepted_host_key_then_password(monkeypatch):
    child = child_for(monkeypatch, [1, 0])
    monkeypatch.setattr(utils.typer, 'confirm', lambda *a, **kw: True)
    assert utils._password_session(['ssh', 'example.invalid'], 'SECRET')
    assert [call.args[0] for call in child.sendline.call_args_list] == ['yes', 'SECRET']
    child.interact.assert_called_once()


@pytest.mark.parametrize('event', [2, 3])
def test_closed_or_timed_out_session_never_gets_secret(monkeypatch, event):
    child = child_for(monkeypatch, [event], exitstatus=255)
    assert not utils._password_session(['ssh', 'example.invalid'], 'SECRET')
    child.sendline.assert_not_called()


def test_failed_authentication_returns_failure(monkeypatch):
    child_for(monkeypatch, [0], exitstatus=255)
    assert not utils._password_session(['ssh', 'example.invalid'], 'SECRET')
