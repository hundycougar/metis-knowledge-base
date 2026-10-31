import io

from test_authentication import MemoryRepository

from personal_assistant_api import auth_admin
from personal_assistant_api.auth import AuthenticationService


def test_bootstrap_cli_uses_getpass_and_does_not_leak_secrets(monkeypatch):
    repository = MemoryRepository()
    monkeypatch.setattr(auth_admin, "_service", lambda: AuthenticationService(repository))
    monkeypatch.setattr(auth_admin.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: " Owner ")
    answers = iter(("a sufficiently long passphrase", "a sufficiently long passphrase"))
    monkeypatch.setattr(auth_admin.getpass, "getpass", lambda prompt: next(answers))
    output = io.StringIO()

    assert auth_admin.main(["bootstrap"], stdout=output) == 0
    text = output.getvalue()
    assert "Owner account bootstrapped" in text
    assert "passphrase" not in text
    assert "argon2" not in text


def test_reset_cli_rejects_mismatched_passwords_without_output_leak(monkeypatch):
    repository = MemoryRepository()
    AuthenticationService(repository).bootstrap("owner", "a sufficiently long passphrase")
    monkeypatch.setattr(auth_admin, "_service", lambda: AuthenticationService(repository))
    monkeypatch.setattr(auth_admin.sys.stdin, "isatty", lambda: True)
    answers = iter(("new sufficiently long password", "different sufficiently long password"))
    monkeypatch.setattr(auth_admin.getpass, "getpass", lambda prompt: next(answers))
    output = io.StringIO()

    assert auth_admin.main(["reset-password"], stdout=output) == 2
    assert "new sufficiently long password" not in output.getvalue()


def test_cli_rejects_non_tty_before_reading_credentials(monkeypatch):
    monkeypatch.setattr(auth_admin.sys.stdin, "isatty", lambda: False)
    output = io.StringIO()
    assert auth_admin.main(["bootstrap"], stdout=output) == 2
    assert "TTY" in output.getvalue()
