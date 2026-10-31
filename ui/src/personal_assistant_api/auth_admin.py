from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Sequence
from typing import TextIO

from personal_assistant_api.auth import (
    AuthenticationService,
    CredentialError,
    PasswordPolicyError,
    UsernameError,
)
from personal_assistant_api.auth_repository import AuthRepository
from personal_assistant_api.database import session_factory


def _service() -> AuthenticationService:
    session = session_factory()()
    # The caller owns commit/rollback/close; attach it without exposing credentials.
    service = AuthenticationService(AuthRepository(session))
    service._operator_session = session  # type: ignore[attr-defined]
    return service


def _password_pair() -> str | None:
    first = getpass.getpass("Passphrase: ")
    second = getpass.getpass("Confirm passphrase: ")
    return first if first == second else None


def _run(command: str, stdout: TextIO) -> int:
    if not sys.stdin.isatty():
        print("Refusing to read credentials without a TTY.", file=stdout)
        return 2
    service = _service()
    session = getattr(service, "_operator_session", None)
    try:
        if command == "bootstrap":
            username = input("Username: ")
            password = _password_pair()
            if password is None:
                print("Passphrase confirmation did not match.", file=stdout)
                return 2
            service.bootstrap(username, password)
            if session is not None:
                session.commit()
            print("Owner account bootstrapped.", file=stdout)
            return 0
        password = _password_pair()
        if password is None:
            print("Passphrase confirmation did not match.", file=stdout)
            return 2
        owner = service.repository.owner()
        if owner is None:
            print("Owner account is not bootstrapped.", file=stdout)
            return 2
        service.reset_password(owner.username, password)
        if session is not None:
            session.commit()
        print("Owner passphrase reset; all sessions revoked.", file=stdout)
        return 0
    except CredentialError, PasswordPolicyError, UsernameError:
        if session is not None:
            session.rollback()
        print("Authentication administration command could not be completed.", file=stdout)
        return 2
    finally:
        if session is not None:
            session.close()


def main(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auth-admin")
    parser.add_argument("command", choices=("bootstrap", "reset-password"))
    args = parser.parse_args(argv)
    return _run(args.command, stdout or sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main())
