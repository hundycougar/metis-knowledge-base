"""Single-owner login for the standalone Metis UI.

The password hash is the same stdlib scrypt string the Hermes dashboard stores in
``HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH`` (``scrypt$n$r$p$<salt_b64>$<dk_b64>``),
so the existing username, hash, and signing secret can be copied across as environment
variables. Sessions are stateless HMAC cookies: the passphrase is checked once, then
the browser sends only the cookie.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TextIO

# Same parameters as plugins/dashboard_auth/basic in hermes-agent.
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SCRYPT_SALT_BYTES = 16
_SIG_LEN = hashlib.sha256().digest_size
# Caps stop a damaged env hash from asking OpenSSL for gigabytes.
_MAX_N = 2**15
_MAX_R = 16
_MAX_P = 2
_MAX_SALT = 64
_MAX_DK = 64

IDLE_SECONDS = 12 * 60 * 60
ABSOLUTE_SECONDS = 7 * 24 * 60 * 60
MINIMUM_PASSWORD_LENGTH = 15
COOKIE_NAME = "metis_session"

_USERNAME_KEYS = (
    "METIS_UI_USERNAME",
    "HERMES_DASHBOARD_BASIC_AUTH_USERNAME",
    "HERMES_DASHBOARD_USER",
)
_HASH_KEYS = (
    "METIS_UI_PASSWORD_HASH",
    "HERMES_DASHBOARD_BASIC_AUTH_PASSWORD_HASH",
    "HERMES_DASHBOARD_PASSWORD_HASH",
)
_PLAINTEXT_KEYS = (
    "METIS_UI_PASSWORD",
    "HERMES_DASHBOARD_BASIC_AUTH_PASSWORD",
    "HERMES_DASHBOARD_PASSWORD",
)
_SECRET_KEYS = (
    "METIS_UI_SECRET",
    "HERMES_DASHBOARD_BASIC_AUTH_SECRET",
    "HERMES_DASHBOARD_SECRET",
)


class MetisAuthConfigError(RuntimeError):
    """The UI process must not start until login is configured."""


@dataclass(frozen=True)
class MetisUiSettings:
    username: str
    password_hash: str
    secret: bytes
    cookie_secure: bool
    fixtures: bool
    public_origin: str


def hash_password(password: str) -> str:
    """Return ``scrypt$n$r$p$<salt_b64>$<dk_b64>``, interchangeable with Hermes."""
    salt = secrets.token_bytes(_SCRYPT_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=64 * 1024 * 1024,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    derived_b64 = base64.b64encode(derived).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${derived_b64}"


def verify_password(password: str, encoded: str) -> bool:
    """Constant-time scrypt check. False for any malformed hash."""
    try:
        scheme, n_text, r_text, p_text, salt_b64, derived_b64 = encoded.split("$")
        if scheme != "scrypt":
            return False
        n, r, p = int(n_text), int(r_text), int(p_text)
        salt = base64.b64decode(salt_b64, validate=True)
        expected = base64.b64decode(derived_b64, validate=True)
    except (ValueError, TypeError):
        return False
    if (
        n < 2
        or n > _MAX_N
        or n & (n - 1)
        or r < 1
        or r > _MAX_R
        or p < 1
        or p > _MAX_P
        or not salt
        or len(salt) > _MAX_SALT
        or not expected
        or len(expected) > _MAX_DK
    ):
        return False
    try:
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
            maxmem=64 * 1024 * 1024,
        )
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(actual, expected)


# Hashed once so an unknown username costs the same scrypt work as a real login.
_DUMMY_HASH = hash_password("metis-ui-dummy-password")


def credentials_match(username: str, password: str, settings: MetisUiSettings) -> bool:
    """True only when both the username and the scrypt hash match.

    The scrypt check always runs, including when the username is wrong, so the two
    failures take the same kind of time.
    """
    supplied = username.encode("utf-8")
    expected = settings.username.encode("utf-8")
    name_ok = len(supplied) == len(expected) and hmac.compare_digest(supplied, expected)
    return verify_password(password, settings.password_hash if name_ok else _DUMMY_HASH) and name_ok


def sign_session(
    username: str,
    secret: bytes,
    *,
    issued_at: int,
    idle_expires_at: int,
    absolute_expires_at: int,
) -> str:
    payload = {
        "abs": absolute_expires_at,
        "iat": issued_at,
        "idle": idle_expires_at,
        "u": username,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    signature = hmac.new(secret, raw, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(raw + signature).decode("ascii")


def read_session(token: str, secret: bytes, *, now: int, username: str) -> dict | None:
    """The session payload, or None when the cookie is missing, forged, or expired."""
    try:
        blob = base64.urlsafe_b64decode(token.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None
    if len(blob) <= _SIG_LEN:
        return None
    raw, signature = blob[:-_SIG_LEN], blob[-_SIG_LEN:]
    expected = hmac.new(secret, raw, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    got = payload.get("u")
    if (
        not isinstance(got, str)
        or len(got) != len(username)
        or not hmac.compare_digest(got, username)
    ):
        return None
    try:
        idle = int(payload["idle"])
        absolute = int(payload["abs"])
    except (KeyError, TypeError, ValueError):
        return None
    if now >= idle or now >= absolute:
        return None
    return payload


def _first(environ: Mapping[str, str], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = environ.get(key, "").strip().strip('"').strip("'")
        if value:
            return value
    return ""


def _decode_secret(value: str) -> bytes:
    text = value.strip()
    candidates: list[bytes] = []
    try:
        candidates.append(base64.b64decode(text, validate=True))
    except (ValueError, TypeError):
        pass
    try:
        candidates.append(bytes.fromhex(text))
    except ValueError:
        pass
    candidates.append(text.encode("utf-8"))
    for raw in candidates:
        if len(raw) >= 16:
            return raw
    raise MetisAuthConfigError(
        "The session secret must be at least 16 bytes (base64, hex, or raw text)."
    )


def _cookie_secure(environ: Mapping[str, str]) -> bool:
    raw = environ.get("METIS_UI_COOKIE_SECURE", "false").strip().lower()
    if raw in {"1", "true", "yes"}:
        return True
    if raw in {"0", "false", "no", ""}:
        return False
    raise MetisAuthConfigError("METIS_UI_COOKIE_SECURE must be true or false")


def settings_from_env(environ: Mapping[str, str] | None = None) -> MetisUiSettings:
    """Load login settings. ``METIS_UI_*`` wins over the Hermes dashboard names."""
    source = os.environ if environ is None else environ
    fixtures = source.get("METIS_UI_FIXTURES", "").strip().lower() in {"1", "true", "yes"}
    deployment = source.get("DEPLOYMENT_ENV", "").strip().lower()
    if fixtures and deployment == "production":
        raise MetisAuthConfigError("METIS_UI_FIXTURES must not be enabled in production")
    username = _first(source, _USERNAME_KEYS)
    password_hash = _first(source, _HASH_KEYS)
    if not password_hash:
        plaintext = _first(source, _PLAINTEXT_KEYS)
        if plaintext:
            # Hashed in memory only. Prefer a scrypt hash so the passphrase is not at rest.
            password_hash = hash_password(plaintext)
    secret_text = _first(source, _SECRET_KEYS)
    if not username or not password_hash or not secret_text:
        raise MetisAuthConfigError(
            "Metis UI login is not configured. Set METIS_UI_USERNAME, "
            "METIS_UI_PASSWORD_HASH, and METIS_UI_SECRET, or copy "
            "HERMES_DASHBOARD_BASIC_AUTH_USERNAME, _PASSWORD_HASH, and _SECRET."
        )
    parts = password_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        raise MetisAuthConfigError(
            "The password hash must look like scrypt$16384$8$1$<salt>$<hash>. "
            "Generate one with: python -m personal_assistant_api.metis_auth hash"
        )
    return MetisUiSettings(
        username=username,
        password_hash=password_hash,
        secret=_decode_secret(secret_text),
        cookie_secure=_cookie_secure(source),
        fixtures=fixtures,
        public_origin=source.get("METIS_UI_PUBLIC_ORIGIN", "").strip().rstrip("/"),
    )


def _hash_command(stdout: TextIO) -> int:
    if not sys.stdin.isatty():
        print("Refusing to read a passphrase without a TTY.", file=stdout)
        return 2
    first = getpass.getpass("Passphrase: ")
    second = getpass.getpass("Confirm passphrase: ")
    if first != second:
        print("Passphrase confirmation did not match.", file=stdout)
        return 2
    if len(first) < MINIMUM_PASSWORD_LENGTH:
        print(
            f"Passphrase must be at least {MINIMUM_PASSWORD_LENGTH} characters.",
            file=stdout,
        )
        return 2
    print(hash_password(first), file=stdout)
    return 0


def main(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m personal_assistant_api.metis_auth")
    parser.add_argument("command", choices=("hash",))
    args = parser.parse_args(argv)
    if args.command == "hash":
        return _hash_command(stdout or sys.stdout)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
