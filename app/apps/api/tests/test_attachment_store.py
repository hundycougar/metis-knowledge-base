from __future__ import annotations

from personal_assistant_api.attachment_store import (
    S3AttachmentStore,
    attachment_store_from_environment,
)


def test_store_is_disabled_without_a_bucket() -> None:
    assert attachment_store_from_environment({}) is None


def test_s3_store_writes_private_encrypted_objects() -> None:
    calls: list[dict[str, object]] = []

    class Client:
        def put_object(self, **kwargs: object) -> None:
            calls.append(kwargs)

    S3AttachmentStore("bucket", "captures/", Client()).put("captures/k.png", b"x", "image/png")

    assert calls == [
        {
            "Bucket": "bucket",
            "Key": "captures/k.png",
            "Body": b"x",
            "ContentType": "image/png",
            "ServerSideEncryption": "AES256",
        }
    ]
