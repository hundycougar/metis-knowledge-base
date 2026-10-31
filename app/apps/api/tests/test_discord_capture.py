from __future__ import annotations

from personal_assistant_api.discord_capture import (
    DiscordCaptureConfig,
    DiscordCapturePoller,
    config_from_environment,
)

OWNER, STRANGER = "111", "999"
CONFIG = DiscordCaptureConfig("token", "c1", frozenset({OWNER}))


def _message(message_id: str, author: str, content: str = "", attachments=None, bot=False):
    return {
        "id": message_id,
        "author": {"id": author, "bot": bot},
        "content": content,
        "timestamp": "2026-09-28T01:00:00+00:00",
        "attachments": attachments or [],
    }


class Api:
    def __init__(self, messages):
        self.messages = messages
        self.reactions: list[str] = []
        self.after: list[str | None] = []

    def messages_after(self, channel_id, after):
        self.after.append(after)
        return [m for m in self.messages if after is None or int(m["id"]) > int(after)]

    def react(self, channel_id, message_id, emoji):
        self.reactions.append(message_id)

    def download(self, url):
        return b"bytes:" + url.encode()


class Service:
    def __init__(self, fail_on: str | None = None):
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.fail_on = fail_on

    def capture(self, channel, **kwargs):
        if kwargs.get("text") == self.fail_on:
            raise RuntimeError("db down")
        self.calls.append(("text", {"channel": channel, **kwargs}))
        return {}

    def capture_file(self, channel, **kwargs):
        self.calls.append(("file", {"channel": channel, **kwargs}))


def _poller(api: Api, service: Service) -> DiscordCapturePoller:
    return DiscordCapturePoller(CONFIG, api, lambda action: action(service))


def test_only_owner_messages_are_captured_verbatim_then_acknowledged() -> None:
    api = Api(
        [
            _message("1", OWNER, "Call plumber https://e.com"),
            _message("2", STRANGER, "spam"),
            _message("3", OWNER, "bot echo", bot=True),
            _message("4", OWNER, ""),
        ]
    )
    service = Service()

    assert _poller(api, service).poll() == 1  # message 4 is empty: nothing stored, no ✅

    ((kind, call),) = service.calls
    assert kind == "text" and call["channel"] == "discord"
    assert call["text"] == "Call plumber https://e.com"
    assert call["external_id"] == "discord:1"
    assert call["provenance"]["discord_message_id"] == "1"
    assert api.reactions == ["1"]


def test_attachments_become_files_carrying_the_message_text() -> None:
    attachment = {
        "url": "https://cdn.discordapp.com/a.png",
        "filename": "a.png",
        "content_type": "image/png",
    }
    api = Api([_message("7", OWNER, "whiteboard", [attachment])])
    service = Service()

    _poller(api, service).poll()

    ((kind, call),) = service.calls
    assert kind == "file"
    assert call["data"] == b"bytes:https://cdn.discordapp.com/a.png"
    assert (call["filename"], call["content_type"], call["text"]) == (
        "a.png",
        "image/png",
        "whiteboard",
    )


def test_cursor_advances_and_a_failure_stops_so_the_message_is_retried() -> None:
    api = Api(
        [_message("1", OWNER, "ok"), _message("2", OWNER, "boom"), _message("3", OWNER, "later")]
    )
    service = Service(fail_on="boom")
    poller = _poller(api, service)

    assert poller.poll() == 1
    assert poller.cursor == "1"
    assert api.reactions == ["1"]

    service.fail_on = None
    assert poller.poll() == 2
    assert poller.cursor == "3"
    assert api.after == [None, "1"]


def test_config_requires_token_channel_and_authors() -> None:
    assert (
        config_from_environment({"DISCORD_BOT_TOKEN": "t", "DISCORD_CAPTURE_CHANNEL_ID": "c"})
        is None
    )
    config = config_from_environment(
        {
            "DISCORD_BOT_TOKEN": "t",
            "DISCORD_CAPTURE_CHANNEL_ID": "c",
            "DISCORD_CAPTURE_AUTHOR_IDS": "1, 2",
        }
    )
    assert config is not None and config.author_ids == frozenset({"1", "2"})
