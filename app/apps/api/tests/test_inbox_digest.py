from __future__ import annotations

from datetime import UTC, datetime, timedelta

from personal_assistant_api.inbox_digest import render_digest, render_summary

NOW = datetime(2026, 9, 28, 13, 0, tzinfo=UTC)


def _proposal(action: str, hours_old: int, **proposed: object) -> dict[str, object]:
    return {
        "action": action,
        "confidence": 0.8,
        "captured_text": "Call   plumber\nabout leak",
        "captured_at": NOW - timedelta(hours=hours_old),
        "project_title": "Home" if action == "TASK" else None,
        "proposed": {"title": "Call plumber", "tags": ["home"], "due_date": None, **proposed},
    }


def test_nothing_pending_renders_nothing_for_a_silent_cron_tick() -> None:
    assert render_digest([], NOW) == ""
    assert render_summary([], NOW) == ""


def test_digest_numbers_items_and_flags_stale_ones() -> None:
    digest = render_digest(
        [_proposal("TASK", 60, due_date="2026-10-02"), _proposal("DISCARD", 1)], NOW
    )

    assert "**Metis inbox — 2 to review**" in digest
    assert "1 have waited more than 48 hours" in digest
    assert "1. ✅ **TASK** Call plumber" in digest
    assert "→ Home" in digest and "due 2026-10-02" in digest and "#home" in digest
    assert "2. 🗑️ **DISCARD**" in digest
    assert "_Call plumber about leak_" in digest
    assert "approve 1 3" in digest


def test_push_summary_carries_counts_but_no_captured_content() -> None:
    summary = render_summary([_proposal("TASK", 60), _proposal("NOTE", 2)], NOW)

    assert summary == "Metis: 2 capture(s) to review (1 waiting over 48h)"
    assert "plumber" not in summary


def test_email_digest_is_sent_only_when_configured() -> None:
    from personal_assistant_api.inbox_digest import send_email_digest

    sent: list[object] = []

    class Smtp:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.gmail.com", 465)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def login(self, user, password):
            sent.append(("login", user))

        def send_message(self, message):
            sent.append(message)

    env = {
        "EMAIL_CAPTURE_ADDRESS": "metis@gmail.com",
        "EMAIL_CAPTURE_APP_PASSWORD": "pw",
        "EMAIL_DIGEST_TO": "james@gmail.com",
    }
    assert send_email_digest("**Metis inbox — 2**", 2, {}, Smtp) is False
    assert send_email_digest("", 0, env, Smtp) is False
    assert send_email_digest("**Metis inbox — 2**", 2, env, Smtp) is True
    message = sent[1]
    assert message["Subject"] == "Metis inbox — 2 to review" and message["To"] == "james@gmail.com"
    body = message.get_content()
    assert "**" not in body
    assert "Discord" not in body
    assert "Review tab" in body


def test_email_digest_uses_starttls_on_port_587() -> None:
    from personal_assistant_api.inbox_digest import send_email_digest

    calls: list[str] = []

    class Plain:
        def __init__(self, host, port, timeout):
            calls.append(f"{host}:{port}")

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def starttls(self):
            calls.append("starttls")

        def login(self, user, password):
            calls.append("login")

        def send_message(self, message):
            calls.append("sent")

    env = {
        "EMAIL_CAPTURE_ADDRESS": "m@gmx.com",
        "EMAIL_CAPTURE_APP_PASSWORD": "pw",
        "EMAIL_DIGEST_TO": "j@gmail.com",
        "EMAIL_CAPTURE_SMTP_HOST": "mail.gmx.com",
        "EMAIL_CAPTURE_SMTP_PORT": "587",
    }
    assert send_email_digest("digest", 1, env, starttls_factory=Plain) is True
    assert calls == ["mail.gmx.com:587", "starttls", "login", "sent"]


def test_email_digest_prefers_the_gmail_api_when_a_token_is_configured(
    monkeypatch, tmp_path
) -> None:
    import json

    import personal_assistant_api.gmail_capture as gmail_capture
    from personal_assistant_api.inbox_digest import send_email_digest

    token = tmp_path / "token.json"
    token.write_text(json.dumps({"account": "hundycougar@gmail.com"}))
    sent: list[bytes] = []
    monkeypatch.setattr(gmail_capture.GmailApi, "send_raw", lambda self, raw: sent.append(raw))

    env = {"GMAIL_TOKEN_FILE": str(token), "EMAIL_DIGEST_TO": "hundycougar@gmail.com"}
    assert send_email_digest("**2 to review**", 2, env) is True
    assert b"Subject: Metis inbox" in sent[0] and b"From: hundycougar@gmail.com" in sent[0]


def test_email_digest_is_a_no_op_until_the_gmail_token_exists(tmp_path) -> None:
    from personal_assistant_api.inbox_digest import send_email_digest

    env = {"GMAIL_TOKEN_FILE": str(tmp_path / "missing.json"), "EMAIL_DIGEST_TO": "a@b.c"}
    assert send_email_digest("digest", 1, env) is False
