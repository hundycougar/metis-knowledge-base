import asyncio
import base64

import pytest

from personal_assistant_api.core import ValidationError
from personal_assistant_api.knowledge_attachments import (
    MAX_ATTACHMENT_BYTES,
    clean_filename,
    decode_image,
    sniff_image_type,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_sniff_accepts_the_four_inline_image_types_only() -> None:
    assert sniff_image_type(PNG) == "image/png"
    assert sniff_image_type(JPEG) == "image/jpeg"
    assert sniff_image_type(GIF) == "image/gif"
    assert sniff_image_type(WEBP) == "image/webp"
    assert sniff_image_type(b"<svg xmlns='http://www.w3.org/2000/svg'/>") is None
    assert sniff_image_type(b"%PDF-1.7") is None


def test_decode_infers_type_and_checks_a_claimed_one() -> None:
    assert decode_image(_b64(PNG), None) == (PNG, "image/png")
    assert decode_image(_b64(JPEG), "image/jpg")[1] == "image/jpeg"
    with pytest.raises(ValidationError, match="does not match"):
        decode_image(_b64(PNG), "image/gif")


def test_decode_rejects_bad_base64_empty_non_images_and_oversize() -> None:
    with pytest.raises(ValidationError, match="base64"):
        decode_image("not base64!!", None)
    with pytest.raises(ValidationError):
        decode_image("", None)
    with pytest.raises(ValidationError, match="only PNG"):
        decode_image(_b64(b"hello world"), None)
    too_big = b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_ATTACHMENT_BYTES
    with pytest.raises(ValidationError, match="exceeds"):
        decode_image(_b64(too_big), None)


def test_clean_filename_matches_the_ui_rule() -> None:
    assert clean_filename("../../etc/x.png") == "x.png"
    assert clean_filename('a"b\n.png') == "ab.png"
    assert clean_filename("") == "attachment"


def test_attach_tool_is_registered_for_writes_but_not_on_the_read_only_server() -> None:
    from personal_assistant_api.mcp_server import READ_ONLY_TOOL_NAMES, build_server

    calls = []

    class Stub:
        def attach_knowledge(self, document_id, filename, content_base64, content_type):
            calls.append((document_id, filename, content_base64, content_type))
            return {"attachment_id": "a", "deduplicated": False}

    server = build_server(tool_service=Stub(), read_only=False)
    asyncio.run(
        server.call_tool(
            "assistant.knowledge.attach",
            {"document_id": "d", "filename": "x.png", "content_base64": "eA=="},
        )
    )
    assert calls == [("d", "x.png", "eA==", None)]
    assert "assistant.knowledge.attach" not in READ_ONLY_TOOL_NAMES
    readonly = build_server(tool_service=Stub(), read_only=True)
    names = {tool.name for tool in asyncio.run(readonly.list_tools())}
    assert "assistant.knowledge.attach" not in names
