"""Original-file storage for captures (S3 per the fixed architecture)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol


class AttachmentStore(Protocol):
    prefix: str

    def put(self, key: str, data: bytes, content_type: str) -> None: ...

    def get(self, key: str) -> bytes: ...


class S3AttachmentStore:
    """Writes private, server-side-encrypted objects under a fixed key prefix."""

    def __init__(self, bucket: str, prefix: str, client: Any) -> None:
        self.bucket = bucket
        self.prefix = prefix
        self._client = client

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            ServerSideEncryption="AES256",
        )

    def get(self, key: str) -> bytes:
        return self._client.get_object(Bucket=self.bucket, Key=key)["Body"].read()


def attachment_store_from_environment(environ: Mapping[str, str]) -> S3AttachmentStore | None:
    """Return the configured store, or None when file capture is not configured."""
    bucket = environ.get("CAPTURE_S3_BUCKET", "").strip()
    if not bucket:
        return None
    import boto3  # imported lazily so text-only deployments never load it

    client = boto3.client("s3", region_name=environ.get("CAPTURE_S3_REGION") or None)
    prefix = environ.get("CAPTURE_S3_PREFIX", "captures/").strip() or "captures/"
    return S3AttachmentStore(bucket, prefix, client)
