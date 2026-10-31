from __future__ import annotations

from email import message_from_bytes, policy
from email.message import EmailMessage

from personal_assistant_api.email_capture import (
    EmailCaptureConfig,
    EmailCapturePoller,
    authenticated_sender,
    config_from_environment,
    html_to_text,
    message_body,
)

ALLOWED = frozenset({"james@gmail.com", "james@work.com"})
GOOD_AUTH = (
    "mx.google.com; dkim=pass header.i=@gmail.com; spf=pass; dmarc=pass header.from=gmail.com"
)


def _email(sender="James <james@gmail.com>", auth=(GOOD_AUTH,), html=False, attachment=False):
    message = EmailMessage()
    for value in auth:
        message["Authentication-Results"] = value
    message["From"] = sender
    message["Subject"] = "Fwd: Contract renewal"
    message["Message-ID"] = "<abc@mail.gmail.com>"
    if html:
        message.set_content(
            "<html><head><style>x{}</style></head><body><p>Renew by <b>Oct 3</b></p></body></html>",
            subtype="html",
        )
    else:
        message.set_content("Renew by Oct 3")
    if attachment:
        message.add_attachment(
            b"%PDF-1", maintype="application", subtype="pdf", filename="contract.pdf"
        )
    raw = message.as_bytes()
    return message_from_bytes(raw, policy=policy.default), raw


def test_only_allowlisted_senders_verified_by_our_server_are_accepted() -> None:
    assert authenticated_sender(_email()[0], ALLOWED) == "james@gmail.com"
    assert authenticated_sender(_email("x@evil.com")[0], ALLOWED) is None
    failed = "mx.google.com; dkim=fail; spf=softfail; dmarc=fail"
    assert authenticated_sender(_email(auth=(failed,))[0], ALLOWED) is None
    assert authenticated_sender(_email(auth=())[0], ALLOWED) is None


def test_forged_lower_headers_and_unaligned_dkim_are_rejected() -> None:
    forged = _email(auth=("mx.google.com; dkim=fail; dmarc=fail", GOOD_AUTH))[0]
    assert authenticated_sender(forged, ALLOWED) is None
    other_server = _email(auth=("evil.example; dmarc=pass",))[0]
    assert authenticated_sender(other_server, ALLOWED) is None
    unaligned = _email(
        "james@work.com", auth=("mx.google.com; dkim=pass header.i=@spammer.io; dmarc=none",)
    )[0]
    assert authenticated_sender(unaligned, ALLOWED) is None
    aligned = _email(
        "james@work.com", auth=("mx.google.com; dkim=pass header.d=work.com; dmarc=none",)
    )[0]
    assert authenticated_sender(aligned, ALLOWED) == "james@work.com"


def test_html_bodies_become_readable_text() -> None:
    assert message_body(_email(html=True)[0]) == "Renew by Oct 3"
    assert html_to_text("<p>a</p><script>bad()</script><p>b</p>") == "a\nb"


class Mailbox:
    def __init__(self, messages):
        self.messages = messages
        self.seen: list[bytes] = []
        self.ignored: list[bytes] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def unseen(self):
        return self.messages

    def mark_seen(self, uid):
        self.seen.append(uid)

    def move_to_ignored(self, uid):
        self.ignored.append(uid)

    def owner_sent(self, uid):
        return None


class Service:
    def __init__(self, fail: bool = False):
        self.calls: list[dict[str, object]] = []
        self.fail = fail

    def capture_file(self, channel, **kwargs):
        if self.fail:
            raise RuntimeError("db down")
        self.calls.append({"channel": channel, **kwargs})


CONFIG = EmailCaptureConfig("imap", "metis@gmail.com", "pw", ALLOWED, "mx.google.com")


def test_poll_keeps_raw_email_and_splits_attachments_then_marks_seen() -> None:
    _, raw = _email(attachment=True)
    _, spoofed = _email("x@evil.com")
    mailbox = Mailbox([(b"1", raw), (b"2", spoofed)])
    service = Service()

    captured = EmailCapturePoller(CONFIG, lambda: mailbox, lambda action: action(service)).poll()

    assert captured == 1
    email_item, pdf_item = service.calls
    assert email_item["content_type"] == "message/rfc822" and email_item["data"] == raw
    assert email_item["text"] == "Fwd: Contract renewal\n\nRenew by Oct 3"
    assert email_item["provenance"]["email_message_id"] == "<abc@mail.gmail.com>"
    assert email_item["extract_url"] is False
    assert (pdf_item["filename"], pdf_item["content_type"]) == ("contract.pdf", "application/pdf")
    assert mailbox.seen == [b"1"]
    assert mailbox.ignored == [b"2"]  # spoofed mail leaves the queue but is not deleted


def test_failed_capture_stays_unseen_for_retry() -> None:
    _, raw = _email()
    mailbox = Mailbox([(b"1", raw)])

    captured = EmailCapturePoller(CONFIG, lambda: mailbox, lambda a: a(Service(fail=True))).poll()

    assert captured == 0 and mailbox.seen == []


def test_config_requires_address_password_and_allowlist() -> None:
    assert (
        config_from_environment({"EMAIL_CAPTURE_ADDRESS": "a", "EMAIL_CAPTURE_APP_PASSWORD": "b"})
        is None
    )
    config = config_from_environment(
        {
            "EMAIL_CAPTURE_ADDRESS": "a",
            "EMAIL_CAPTURE_APP_PASSWORD": "b",
            "EMAIL_CAPTURE_ALLOWED_SENDERS": "James@Gmail.com, x@y.z",
        }
    )
    assert config is not None and config.allowed_senders == frozenset({"james@gmail.com", "x@y.z"})
    assert config.host == "imap.gmail.com" and config.authserv_id == "mx.google.com"
    other = {
        "EMAIL_CAPTURE_ADDRESS": "a@gmx.com",
        "EMAIL_CAPTURE_APP_PASSWORD": "b",
        "EMAIL_CAPTURE_ALLOWED_SENDERS": "x@y.z",
        "EMAIL_CAPTURE_IMAP_HOST": "imap.gmx.com",
    }
    assert config_from_environment(other) is None  # unknown provider: authserv id required
    configured = config_from_environment({**other, "EMAIL_CAPTURE_AUTHSERV_ID": "mx.gmx.net"})
    assert configured is not None and configured.authserv_id == "mx.gmx.net"


def test_authserv_id_is_configurable_per_provider() -> None:
    gmx = _email(auth=("mx.gmx.net; dkim=pass header.i=@gmail.com; dmarc=pass",))[0]
    assert authenticated_sender(gmx, ALLOWED, "mx.gmx.net") == "james@gmail.com"
    assert authenticated_sender(gmx, ALLOWED) is None


def test_yahoo_rotating_receiving_hosts_match_the_trusted_domain() -> None:
    yahoo = _email(
        auth=(
            "atlas321.free.mail.bf1.yahoo.com; dkim=pass header.i=@gmail.com; "
            "dmarc=pass(p=NONE) header.from=gmail.com",
        )
    )[0]
    assert authenticated_sender(yahoo, ALLOWED, "yahoo.com") == "james@gmail.com"
    lookalike = _email(auth=("atlas1.evilyahoo.com; dmarc=pass",))[0]
    assert authenticated_sender(lookalike, ALLOWED, "yahoo.com") is None
    config = config_from_environment(
        {
            "EMAIL_CAPTURE_ADDRESS": "m@yahoo.com",
            "EMAIL_CAPTURE_APP_PASSWORD": "p",
            "EMAIL_CAPTURE_ALLOWED_SENDERS": "x@y.z",
            "EMAIL_CAPTURE_IMAP_HOST": "imap.mail.yahoo.com",
        }
    )
    assert config is not None and config.authserv_id == "yahoo.com"
