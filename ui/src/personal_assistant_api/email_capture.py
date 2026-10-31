"""Dedicated capture mailbox → Metis inbox, with no model involved.

The capture worker polls the mailbox over IMAP. Each unseen message from an allowlisted sender
that passed the receiving server's DKIM/DMARC checks is stored through ``CaptureService``: the
raw ``.eml`` is kept as the original (content-addressed, so re-reads are idempotent) with the
subject and body as the capture text, and every real attachment becomes its own capture (so
images get described). Messages are marked seen only after their capture commits.
"""

from __future__ import annotations

import imaplib
import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import getaddresses
from html.parser import HTMLParser
from typing import Protocol

from personal_assistant_api.capture_service import CaptureService

logger = logging.getLogger(__name__)

CHANNEL = "email"
_MAX_BODY_CHARACTERS = 20_000


IGNORED_FOLDER = "Metis-Ignored"
_KNOWN_AUTHSERV_IDS = {"imap.gmail.com": "mx.google.com", "imap.mail.yahoo.com": "yahoo.com"}


@dataclass(frozen=True)
class EmailCaptureConfig:
    host: str
    address: str
    password: str
    allowed_senders: frozenset[str]
    authserv_id: str


def config_from_environment(environ: Mapping[str, str]) -> EmailCaptureConfig | None:
    """Return the mailbox config, or None until every required setting is present.

    ``EMAIL_CAPTURE_AUTHSERV_ID`` names the receiving server whose Authentication-Results header
    is trusted; it is known for Gmail and must be set for other providers (see ``--inspect``).
    """
    address = environ.get("EMAIL_CAPTURE_ADDRESS", "").strip()
    password = environ.get("EMAIL_CAPTURE_APP_PASSWORD", "").strip()
    senders = frozenset(
        value.strip().lower()
        for value in environ.get("EMAIL_CAPTURE_ALLOWED_SENDERS", "").split(",")
        if value.strip()
    )
    host = environ.get("EMAIL_CAPTURE_IMAP_HOST", "imap.gmail.com").strip()
    authserv_id = environ.get("EMAIL_CAPTURE_AUTHSERV_ID", "").strip() or _KNOWN_AUTHSERV_IDS.get(
        host, ""
    )
    if not address or not password or not senders or not authserv_id:
        return None
    return EmailCaptureConfig(host, address, password, senders, authserv_id)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in {"script", "style", "head"}:
            self._skip += 1
        elif tag in {"br", "p", "div", "tr", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "head"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    return re.sub(r"\n\s*\n+", "\n\n", "".join(extractor.parts)).strip()


def authenticated_sender(
    message: EmailMessage, allowed: frozenset[str], authserv_id: str = "mx.google.com"
) -> str | None:
    """Return the From address when it is allowlisted and the receiving server verified it.

    The From header is trivially forged, and a sender can add fake Authentication-Results
    headers, so only the topmost one — stamped by our receiving server — is trusted. It must
    report ``dmarc=pass``, or ``dkim=pass`` for the sender's own domain (alignment).
    """
    addresses = [address.lower() for _, address in getaddresses([str(message.get("From", ""))])]
    if len(addresses) != 1 or addresses[0] not in allowed:
        return None
    headers = message.get_all("Authentication-Results", [])
    if not headers:
        return None
    results = str(headers[0])
    server = results.split(";", 1)[0].strip().lower()
    trusted = authserv_id.lower()
    # Exact id (mx.google.com) or any host under a trusted domain (Yahoo rotates atlasNNN hosts).
    if server != trusted and not server.endswith("." + trusted):
        return None
    if re.search(r"\bdmarc=pass\b", results, re.IGNORECASE):
        return addresses[0]
    domain = re.escape(addresses[0].rsplit("@", 1)[-1])
    aligned = rf"\bdkim=pass\b[^;]*\bheader\.(?:d={domain}\b|i=[^\s;]*@{domain}\b)"
    return addresses[0] if re.search(aligned, results, re.IGNORECASE) else None


def message_body(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = str(part.get_content())
    if part.get_content_type() == "text/html":
        content = html_to_text(content)
    return content.strip()[:_MAX_BODY_CHARACTERS]


class Mailbox(Protocol):
    def __enter__(self) -> Mailbox: ...

    def __exit__(self, *exc: object) -> None: ...

    def unseen(self) -> list[tuple[bytes, bytes]]: ...

    def mark_seen(self, uid: bytes) -> None: ...

    def move_to_ignored(self, uid: bytes) -> None: ...

    def owner_sent(self, uid: bytes) -> str | None: ...


class ImapMailbox:
    """Short-lived IMAP session: open per poll, close after."""

    def __init__(self, config: EmailCaptureConfig) -> None:
        self.config = config
        self._connection: imaplib.IMAP4_SSL | None = None

    def __enter__(self) -> ImapMailbox:
        self._connection = imaplib.IMAP4_SSL(self.config.host, timeout=30)
        self._connection.login(self.config.address, self.config.password)
        self._connection.select("INBOX")
        return self

    def __exit__(self, *exc: object) -> None:
        if self._connection is not None:
            try:
                self._connection.logout()
            except Exception:
                pass

    def unseen(self) -> list[tuple[bytes, bytes]]:
        assert self._connection is not None
        _, data = self._connection.uid("search", None, "UNSEEN")
        messages = []
        for uid in (data[0] or b"").split()[:20]:
            _, fetched = self._connection.uid("fetch", uid, "(BODY.PEEK[])")
            raw = next((part[1] for part in fetched if isinstance(part, tuple)), None)
            if raw:
                messages.append((uid, raw))
        return messages

    def mark_seen(self, uid: bytes) -> None:
        assert self._connection is not None
        self._connection.uid("store", uid, "+FLAGS", "(\\Seen)")

    def owner_sent(self, uid: bytes) -> str | None:
        return None  # IMAP gives no trustworthy proof of who sent a message

    def move_to_ignored(self, uid: bytes) -> None:
        """Move out of the queue without deleting (the owner can still review it)."""
        assert self._connection is not None
        self._connection.create(IGNORED_FOLDER)  # harmless error if it already exists
        status, _ = self._connection.uid("copy", uid, IGNORED_FOLDER)
        if status == "OK":
            self._connection.uid("store", uid, "+FLAGS", "(\\Deleted)")
            self._connection.expunge()
        else:  # could not copy: at least stop re-reading it
            self.mark_seen(uid)


class EmailCapturePoller:
    def __init__(
        self,
        config: EmailCaptureConfig,
        mailbox_factory: Callable[[], Mailbox],
        run_in_session: Callable[[Callable[[CaptureService], object]], object],
    ) -> None:
        self.config = config
        self.mailbox_factory = mailbox_factory
        self.run_in_session = run_in_session

    def poll(self) -> int:
        """Capture unseen mail; a failed capture stays unseen and is retried next poll."""
        captured = 0
        with self.mailbox_factory() as mailbox:
            for uid, raw in mailbox.unseen():
                message = message_from_bytes(raw, policy=policy.default)
                assert isinstance(message, EmailMessage)
                sender = authenticated_sender(
                    message, self.config.allowed_senders, self.config.authserv_id
                ) or self._owner_sender(mailbox, uid, message)
                if sender is None:
                    logger.warning(
                        "Moved email to %s: not from an authenticated allowed sender",
                        IGNORED_FOLDER,
                    )
                    mailbox.move_to_ignored(uid)
                    continue
                try:
                    self.run_in_session(
                        lambda service, m=message, r=raw, s=sender: self._store(service, m, r, s)
                    )
                except Exception:
                    logger.exception("Email capture failed")
                    continue
                mailbox.mark_seen(uid)
                captured += 1
        return captured

    def _owner_sender(self, mailbox: Mailbox, uid: bytes, message: EmailMessage) -> str | None:
        """Accept mail the mailbox itself proves the (allowlisted) owner sent, e.g. a Gmail
        self-forward to a plus address, which carries no Authentication-Results."""
        owner = mailbox.owner_sent(uid)
        addresses = [a.lower() for _, a in getaddresses([str(message.get("From", ""))])]
        if owner and owner in self.config.allowed_senders and addresses == [owner]:
            return owner
        return None

    def _store(
        self, service: CaptureService, message: EmailMessage, raw: bytes, sender: str
    ) -> None:
        subject = str(message.get("Subject", "")).strip()
        body = message_body(message)
        text = "\n\n".join(part for part in (subject, body) if part) or "(empty email)"
        provenance = {
            "email_message_id": str(message.get("Message-ID", "")).strip() or None,
            "email_from": sender,
            "email_date": str(message.get("Date", "")) or None,
            "email_subject": subject or None,
        }
        service.capture_file(
            CHANNEL,
            data=raw,
            filename="message.eml",
            content_type="message/rfc822",
            text=text,
            title=subject or None,
            provenance=provenance,
            extract_url=False,  # an email's first link is often tracking/unsubscribe noise
        )
        for part in message.iter_attachments():
            data = part.get_payload(decode=True)
            if not isinstance(data, bytes) or not data:
                continue
            service.capture_file(
                CHANNEL,
                data=data,
                filename=part.get_filename() or "attachment",
                content_type=part.get_content_type(),
                text=f"Attachment from email: {subject}" if subject else None,
                title=None,
                provenance=provenance,
                extract_url=False,
            )


def inspect(config_environ: Mapping[str, str]) -> None:
    """Print From and Authentication-Results of unseen mail, without marking anything."""
    host = config_environ.get("EMAIL_CAPTURE_IMAP_HOST", "imap.gmail.com").strip()
    connection = imaplib.IMAP4_SSL(host, timeout=30)
    try:
        connection.login(
            config_environ["EMAIL_CAPTURE_ADDRESS"], config_environ["EMAIL_CAPTURE_APP_PASSWORD"]
        )
        connection.select("INBOX", readonly=True)
        _, data = connection.uid("search", None, "UNSEEN")
        for uid in (data[0] or b"").split()[:5]:
            _, fetched = connection.uid("fetch", uid, "(BODY.PEEK[HEADER])")
            raw = next((part[1] for part in fetched if isinstance(part, tuple)), b"")
            headers = message_from_bytes(raw, policy=policy.default)
            print("From:", headers.get("From"))
            for value in headers.get_all("Authentication-Results", [])[:3]:
                print("  Authentication-Results:", " ".join(str(value).split())[:300])
    finally:
        connection.logout()


if __name__ == "__main__":
    import os
    import sys

    if sys.argv[1:] == ["--inspect"]:
        inspect(os.environ)
    else:
        print("usage: python -m personal_assistant_api.email_capture --inspect")
