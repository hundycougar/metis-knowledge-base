from __future__ import annotations

import base64
import json

from personal_assistant_api.email_capture import EmailCaptureConfig, EmailCapturePoller
from personal_assistant_api.gmail_capture import (
    CAPTURED_LABEL,
    IGNORED_LABEL,
    GmailLabelMailbox,
    gmail_config_from_environment,
)
from tests.test_email_capture import _email

OWNER = "hundycougar@gmail.com"


class FakeApi:
    account = OWNER

    def __init__(self, messages: dict[str, tuple[bytes, list[str]]]) -> None:
        self.messages = messages
        self.calls: list[tuple[str, str, object]] = []

    def label_ids(self, *names):
        return {name: f"id-{name}" for name in names}

    def request(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if path.startswith("/messages?"):
            return {"messages": [{"id": key} for key in self.messages]}
        message_id = path.split("/")[2].split("?")[0]
        if path.endswith("format=raw"):
            raw, labels = self.messages[message_id]
            return {"raw": base64.urlsafe_b64encode(raw).decode(), "labelIds": labels}
        return {}


class Service:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def capture_file(self, channel, **kwargs):
        self.calls.append(kwargs)


CONFIG = EmailCaptureConfig("gmail-api", "", "", frozenset({OWNER}), "mx.google.com")


def test_only_the_label_is_read_and_captured_mail_is_relabelled_not_deleted() -> None:
    _, forwarded = _email(f"James <{OWNER}>", auth=())  # self-forward: no Authentication-Results
    _, spoofed = _email(f"James <{OWNER}>", auth=())  # same From, but not sent by the account
    api = FakeApi({"m1": (forwarded, ["SENT", "id-Metis"]), "m2": (spoofed, ["id-Metis", "INBOX"])})
    service = Service()

    captured = EmailCapturePoller(
        CONFIG, lambda: GmailLabelMailbox(api, "Metis"), lambda action: action(service)
    ).poll()

    assert captured == 1
    from urllib.parse import unquote

    method, path, _ = api.calls[0]
    assert unquote(path) == (
        "/messages?q={label:Metis to:hundycougar+metis@gmail.com} "
        '-label:"Metis/Captured" -label:"Metis/Ignored"&maxResults=20'
    )
    modifies = {path: payload for method, path, payload in api.calls if path.endswith("/modify")}
    assert modifies["/messages/m1/modify"] == {
        "addLabelIds": [f"id-{CAPTURED_LABEL}"],
        "removeLabelIds": ["id-Metis", "UNREAD", "INBOX"],
    }
    assert modifies["/messages/m2/modify"] == {
        "addLabelIds": [f"id-{IGNORED_LABEL}"],
        "removeLabelIds": ["id-Metis", "INBOX"],
    }
    assert not any(method == "DELETE" for method, _, _ in api.calls)


def test_config_requires_an_existing_token_file_and_senders(tmp_path) -> None:
    token = tmp_path / "token.json"
    assert gmail_config_from_environment({"GMAIL_TOKEN_FILE": str(token)}) is None
    token.write_text(json.dumps({"account": OWNER}))
    env = {"GMAIL_TOKEN_FILE": str(token), "EMAIL_CAPTURE_ALLOWED_SENDERS": OWNER}
    config, token_file, label = gmail_config_from_environment(env)
    assert token_file == str(token) and label == "Metis"
    assert config.allowed_senders == frozenset({OWNER})
