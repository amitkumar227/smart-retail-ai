from io import BytesIO
from pathlib import Path
from typing import Protocol

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings


class ObjectStorage(Protocol):
    """Protocol for S3-compatible object storage operations."""

    def put_bytes(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...
    def get_bytes(self, bucket: str, key: str) -> bytes: ...
    def delete_object(self, bucket: str, key: str) -> None: ...


class S3ObjectStorage:
    """MinIO / S3-compatible storage backend."""

    def __init__(self) -> None:
        settings = get_settings()
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
            config=Config(signature_version="s3v4"),
        )

    def ensure_bucket(self, bucket: str) -> None:
        try:
            self.client.head_bucket(Bucket=bucket)
        except ClientError:
            self.client.create_bucket(Bucket=bucket)

    def put_bytes(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self.ensure_bucket(bucket)
        self.client.upload_fileobj(BytesIO(data), bucket, key, ExtraArgs={"ContentType": content_type})

    def get_bytes(self, bucket: str, key: str) -> bytes:
        buf = BytesIO()
        self.client.download_fileobj(bucket, key, buf)
        return buf.getvalue()

    def delete_object(self, bucket: str, key: str) -> None:
        self.client.delete_object(Bucket=bucket, Key=key)


class LocalObjectStorage:
    """Local filesystem storage used in automated tests when MinIO is not running."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir

    def _resolve(self, bucket: str, key: str) -> Path:
        safe_key = key.lstrip("/").replace("..", "_")
        path = self.root_dir / bucket / safe_key
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def put_bytes(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self._resolve(bucket, key).write_bytes(data)

    def get_bytes(self, bucket: str, key: str) -> bytes:
        return self._resolve(bucket, key).read_bytes()

    def delete_object(self, bucket: str, key: str) -> None:
        target = self._resolve(bucket, key)
        if target.exists():
            target.unlink()


_storage_instance: ObjectStorage | None = None


def get_storage() -> ObjectStorage:
    global _storage_instance
    if _storage_instance is None:
        settings = get_settings()
        if settings.STORAGE_BACKEND.lower() == "local":
            _storage_instance = LocalObjectStorage(Path(settings.LOCAL_STORAGE_PATH))
        else:
            _storage_instance = S3ObjectStorage()
    return _storage_instance


def set_storage_override(storage: ObjectStorage | None) -> None:
    """Override the active object storage backend (primarily for tests)."""
    global _storage_instance
    _storage_instance = storage
