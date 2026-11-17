"""Bounded create-only artifact stores. Lambda uses configured S3, never /tmp."""
import os
from pathlib import Path
import re

from .contract import MAX_BYTES


class ConflictError(RuntimeError):
    pass


def checked_key(key):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)+", key) or ".." in key:
        raise ValueError("INVALID_ARTIFACT_KEY")
    return key


def checked_bytes(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("ARTIFACT_SIZE_INVALID")
    return raw


class FileStore:
    """CLI/tests only. Local directory is trusted; not a Lambda storage fallback."""
    def __init__(self, root):
        self.root = Path(root)

    def uri(self, key):
        return "local-artifact/" + checked_key(key)

    def get(self, key):
        path = self.root / checked_key(key)
        try:
            with path.open("rb") as handle:
                return checked_bytes(handle.read(MAX_BYTES + 1))
        except FileNotFoundError:
            return None

    def put_once(self, key, raw):
        checked_bytes(raw)
        path = self.root / checked_key(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as handle:
                handle.write(raw)
        except FileExistsError:
            if self.get(key) != raw:
                raise ConflictError("ARTIFACT_CONFLICT") from None
        if self.get(key) != raw:
            raise RuntimeError("ARTIFACT_READBACK_FAILED")


class S3Store:
    def __init__(self, client, bucket, prefix):
        if not isinstance(bucket, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
            raise ValueError("INVALID_BUCKET")
        if not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", prefix):
            raise ValueError("INVALID_PREFIX")
        self.client, self.bucket, self.prefix = client, bucket, prefix

    def uri(self, key):
        return "s3://" + self.bucket + "/" + self.prefix + "/" + checked_key(key)

    def get(self, key):
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self.prefix + "/" + checked_key(key))
        except Exception as error:
            if getattr(error, "response", {}).get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise RuntimeError("ARTIFACT_READ_FAILED") from None
        body = response["Body"]
        try:
            return checked_bytes(body.read(MAX_BYTES + 1))
        finally:
            body.close()

    def put_once(self, key, raw):
        checked_bytes(raw)
        try:
            self.client.put_object(Bucket=self.bucket, Key=self.prefix + "/" + checked_key(key),
                                   Body=raw, ContentType="application/json", IfNoneMatch="*")
        except Exception as error:
            code = getattr(error, "response", {}).get("Error", {}).get("Code")
            if code != "PreconditionFailed":
                raise RuntimeError("ARTIFACT_WRITE_FAILED") from None
            if self.get(key) != raw:
                raise ConflictError("ARTIFACT_CONFLICT") from None
        if self.get(key) != raw:
            raise RuntimeError("ARTIFACT_READBACK_FAILED")


def configured_store():
    bucket, prefix = os.environ.get("DR_EVIDENCE_BUCKET"), os.environ.get("DR_EVIDENCE_PREFIX")
    if not bucket or not prefix:
        raise RuntimeError("STORAGE_NOT_CONFIGURED")
    # SDK import only at invocation time; package import never makes AWS calls.
    import boto3
    from botocore.config import Config
    return S3Store(boto3.client("s3", config=Config(connect_timeout=5, read_timeout=10,
                                                   retries={"total_max_attempts": 1})), bucket, prefix)
