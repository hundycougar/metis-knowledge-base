#!/usr/bin/env python3
"""Re-authorize a Metis Gmail OAuth token (loopback + PKCE), without printing secrets.

Runs on the metis host as user box (stdlib only, Python 3.10+):

  gmail_reauth.py start  --account personal   # prints only the consent URL
  gmail_reauth.py finish --account personal   # redirect URL on stdin (or --from-env/--from-file)

The OAuth client ("Metis capture", project helpdesk-urxccx) is a Desktop/installed client, so any
http://127.0.0.1:<port>/ redirect is accepted. Nothing listens there: after approving, the browser
shows a "can't connect" page; its address-bar URL (with ?state=&code=) is what ``finish`` reads.
The redirect URL is never taken from argv. Tokens, the code, the verifier and client_secret are
never printed. ``finish`` checks state, exchanges the code with the PKCE verifier, confirms the
Gmail profile email, backs up the old token file, writes the new one atomically (same keys, 600,
owner box), restarts the capture-worker (it caches the token) and runs a refresh test.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import pwd
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

SECRETS = Path("/home/ubuntu/metis-secrets")
BACKUPS = Path("/home/box/metis/backups")
ACCOUNTS = {
    "personal": {
        "token_file": SECRETS / "gmail-capture-token.json",
        "email": "hundycougar@gmail.com",
        "scopes": [
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.send",
        ],
        "restart": ["personal-assistant-design-capture-worker-1"],
    }
}
AUTH_URI = "https://accounts.google.com/o/oauth2/v2/auth"
PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
PENDING_MAX_AGE = 3600  # seconds a started consent stays valid
OWNER = "box"


def die(message: str) -> None:
    print(f"gmail_reauth: ABORT: {message}", file=sys.stderr)
    sys.exit(1)


def pending_path(account: str) -> Path:
    return SECRETS / f".gmail-reauth-{account}.pending.json"


def own(path: Path) -> None:
    if os.geteuid() == 0:
        entry = pwd.getpwnam(OWNER)
        os.chown(path, entry.pw_uid, entry.pw_gid)


def write_private(path: Path, data: str) -> None:
    """Atomic write, mode 600, owner box, in the target's directory."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        own(Path(tmp))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def post_form(url: str, fields: dict[str, str]) -> dict:
    try:
        with urlopen(url, urlencode(fields).encode(), timeout=20) as response:
            return json.loads(response.read())
    except HTTPError as error:
        try:
            body = json.loads(error.read())
        except ValueError:
            body = {}
        die(
            f"Google returned HTTP {error.code}: {body.get('error')}: "
            f"{body.get('error_description')}"
        )
    raise AssertionError  # unreachable


def gmail_email(access_token: str) -> str:
    request = Request(PROFILE, headers={"Authorization": f"Bearer {access_token}"})
    try:
        with urlopen(request, timeout=20) as response:
            return str(json.loads(response.read()).get("emailAddress", "")).lower()
    except HTTPError as error:
        die(f"Gmail profile check failed: HTTP {error.code}")
    raise AssertionError


def load_client(account: str) -> tuple[dict, dict]:
    spec = ACCOUNTS[account]
    old = json.loads(spec["token_file"].read_text())
    for key in ("client_id", "client_secret"):
        if not old.get(key):
            die(f"{spec['token_file']} has no {key}")
    return spec, old


def start(account: str) -> None:
    spec, old = load_client(account)
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(32)
    # A free-looking high port; nothing needs to listen there (the user copies the URL).
    redirect_uri = f"http://127.0.0.1:{secrets.randbelow(20000) + 40000}/"
    write_private(
        pending_path(account),
        json.dumps(
            {
                "account": account,
                "state": state,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "scopes": spec["scopes"],
                "created": time.time(),
            }
        ),
    )
    query = urlencode(
        {
            "client_id": old["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(spec["scopes"]),
            "access_type": "offline",
            "prompt": "consent",
            "login_hint": spec["email"],
            "include_granted_scopes": "false",
            "state": state,
            "code_challenge": challenge.rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
    )
    print(f"{AUTH_URI}?{query}")


def read_redirect(args: argparse.Namespace) -> str:
    if args.from_env:
        value = os.environ.get(args.from_env, "")
    elif args.from_file:
        value = Path(args.from_file).read_text()
    else:
        value = sys.stdin.read()
    value = value.strip()
    if not value:
        die("no redirect URL given (pipe it on stdin, or use --from-env/--from-file)")
    return value


def finish(args: argparse.Namespace) -> None:
    account = args.account
    spec, old = load_client(account)
    pending_file = pending_path(account)
    if not pending_file.is_file():
        die("no pending consent; run 'start' first")
    pending = json.loads(pending_file.read_text())
    if time.time() - float(pending.get("created", 0)) > PENDING_MAX_AGE:
        die("pending consent is older than 1 hour; run 'start' again")

    params = parse_qs(urlparse(read_redirect(args)).query)
    if "error" in params:
        die(f"consent was not granted: {params['error'][0]}")
    state = params.get("state", [""])[0]
    code = params.get("code", [""])[0]
    if not hmac.compare_digest(state.encode(), str(pending["state"]).encode()):
        die("state does not match the pending consent (stale or foreign URL)")
    if not code:
        die("redirect URL has no code")

    granted = post_form(
        old.get("token_uri", "https://oauth2.googleapis.com/token"),
        {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": old["client_id"],
            "client_secret": old["client_secret"],
            "redirect_uri": pending["redirect_uri"],
            "code_verifier": pending["code_verifier"],
        },
    )
    refresh_token = granted.get("refresh_token")
    if not refresh_token:
        die("no refresh_token returned (revoke the app's access at myaccount.google.com and retry)")
    got_scopes = set(str(granted.get("scope", "")).split())
    missing = [s for s in spec["scopes"] if s not in got_scopes]
    if missing:
        die(f"scopes not granted (tick every box on the consent screen): {missing}")
    email = gmail_email(granted["access_token"])
    if email != spec["email"]:
        die(f"signed in as {email or '?'}, expected {spec['email']}; nothing written")

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = BACKUPS / f"pre-gmail-reauth-{stamp}"
    backup_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    own(backup_dir)
    backup = backup_dir / spec["token_file"].name
    shutil.copy2(spec["token_file"], backup)
    os.chmod(backup, 0o600)
    own(backup)

    new = dict(old)  # same keys as before
    new["refresh_token"] = refresh_token
    new["scopes"] = list(spec["scopes"])
    new["account"] = email
    write_private(spec["token_file"], json.dumps(new, indent=2) + "\n")
    pending_file.unlink(missing_ok=True)
    print(f"token for {email} written; old file backed up to {backup}")

    for container in spec["restart"]:
        result = subprocess.run(
            ["docker", "restart", container], capture_output=True, text=True, check=False
        )
        print(f"docker restart {container}: {'ok' if result.returncode == 0 else 'FAILED'}")

    test = post_form(
        new.get("token_uri", "https://oauth2.googleapis.com/token"),
        {
            "grant_type": "refresh_token",
            "refresh_token": new["refresh_token"],
            "client_id": new["client_id"],
            "client_secret": new["client_secret"],
        },
    )
    ok = bool(test.get("access_token")) and gmail_email(test["access_token"]) == email
    print(f"refresh test: {'ok' if ok else 'FAILED'}")
    sys.exit(0 if ok else 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "finish"):
        command = sub.add_parser(name)
        command.add_argument("--account", required=True, choices=sorted(ACCOUNTS))
    finish_parser = sub.choices["finish"]
    finish_parser.add_argument("--from-env", metavar="VAR", help="read the redirect URL from $VAR")
    finish_parser.add_argument(
        "--from-file", metavar="PATH", help="read the redirect URL from PATH"
    )
    args = parser.parse_args()
    os.umask(0o077)
    if args.command == "start":
        start(args.account)
    else:
        finish(args)


if __name__ == "__main__":
    main()
