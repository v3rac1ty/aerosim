"""Object storage abstraction.

Uses S3/MinIO (via boto3) when configured; otherwise falls back to a local
filesystem store so the platform runs with no external dependencies. The same
interface serves both, so the rest of the app is storage-agnostic.
"""

from __future__ import annotations

import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from .config import Settings, get_settings


class Storage(ABC):
    @abstractmethod
    def put_file(self, key: str, src_path: str | Path) -> str: ...

    @abstractmethod
    def put_bytes(self, key: str, data: bytes) -> str: ...

    @abstractmethod
    def download_to(self, key: str, dest_path: str | Path) -> Path: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def read_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def url_for(self, key: str, expires: int = 3600) -> str: ...


class LocalStorage(Storage):
    """Filesystem-backed store rooted at settings.storage_dir."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Prevent path traversal: keys are treated as relative and normalised.
        safe = Path(key.replace("\\", "/"))
        if safe.is_absolute() or ".." in safe.parts:
            raise ValueError(f"Unsafe storage key: {key!r}")
        return self.root / safe

    def put_file(self, key: str, src_path: str | Path) -> str:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src_path, dest)
        return key

    def put_bytes(self, key: str, data: bytes) -> str:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return key

    def download_to(self, key: str, dest_path: str | Path) -> Path:
        src = self._path(key)
        if not src.exists():
            raise FileNotFoundError(key)
        dest_path = Path(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest_path)
        return dest_path

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def read_bytes(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise FileNotFoundError(key)
        return path.read_bytes()

    def url_for(self, key: str, expires: int = 3600) -> str:
        return self._path(key).as_uri()


class S3Storage(Storage):  # pragma: no cover - requires a live S3/MinIO
    """S3 / MinIO-backed store using boto3 with pre-signed URLs only."""

    def __init__(self, settings: Settings):
        import boto3

        self.bucket = settings.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint or None,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
        )
        existing = {b["Name"] for b in self.client.list_buckets().get("Buckets", [])}
        if self.bucket not in existing:
            self.client.create_bucket(Bucket=self.bucket)

    def put_file(self, key: str, src_path: str | Path) -> str:
        self.client.upload_file(str(src_path), self.bucket, key)
        return key

    def put_bytes(self, key: str, data: bytes) -> str:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return key

    def download_to(self, key: str, dest_path: str | Path) -> Path:
        dest_path = Path(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, key, str(dest_path))
        return dest_path

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError:
            return False

    def read_bytes(self, key: str) -> bytes:
        obj = self.client.get_object(Bucket=self.bucket, Key=key)
        return obj["Body"].read()

    def url_for(self, key: str, expires: int = 3600) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires,
        )


def get_storage(settings: Settings | None = None) -> Storage:
    settings = settings or get_settings()
    if settings.s3_endpoint and settings.s3_access_key:
        try:
            return S3Storage(settings)
        except Exception:  # pragma: no cover - fall back if S3 unreachable
            pass
    return LocalStorage(settings.storage_dir)
