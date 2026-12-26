import mimetypes
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

from app.core.config import settings


class BlobStore(ABC):
    """Strategy interface for storing raw markdown notes (Amazon S3 in AWS, local/memory in dev)."""

    @abstractmethod
    def put_object(self, key: str, data: bytes) -> None:
        pass

    @abstractmethod
    def get_object(self, key: str) -> Optional[bytes]:
        pass

    @abstractmethod
    def delete_object(self, key: str) -> None:
        pass


class MemoryBlobStore(BlobStore):
    def __init__(self) -> None:
        self._objects: Dict[str, bytes] = {}

    def put_object(self, key: str, data: bytes) -> None:
        self._objects[key] = data

    def get_object(self, key: str) -> Optional[bytes]:
        return self._objects.get(key)

    def delete_object(self, key: str) -> None:
        self._objects.pop(key, None)


class LocalBlobStore(BlobStore):
    """Filesystem-backed BlobStore for local development without AWS credentials."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if self.root != target and self.root not in target.parents:
            raise ValueError("Invalid blob key path")
        return target

    def put_object(self, key: str, data: bytes) -> None:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get_object(self, key: str) -> Optional[bytes]:
        path = self._resolve(key)
        return path.read_bytes() if path.is_file() else None

    def delete_object(self, key: str) -> None:
        path = self._resolve(key)
        if path.is_file():
            path.unlink()


class S3BlobStore(BlobStore):
    """Amazon S3 BlobStore for cloud production deployments."""

    def __init__(self, bucket: str, region: str) -> None:
        import boto3  # lazy import so local dev/tests run without boto3

        if not bucket:
            raise RuntimeError("S3_BUCKET must be configured when VAULT_STORAGE_BACKEND=s3")
        self.bucket = bucket
        self.client = boto3.client("s3", region_name=region)

    def put_object(self, key: str, data: bytes) -> None:
        if key.lower().endswith(".md"):
            ctype = "text/markdown; charset=utf-8"
        else:
            ctype = mimetypes.guess_type(key)[0] or "application/octet-stream"
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=ctype)

    def get_object(self, key: str) -> Optional[bytes]:
        try:
            resp = self.client.get_object(Bucket=self.bucket, Key=key)
            return resp["Body"].read()
        except Exception:
            return None

    def delete_object(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


@lru_cache(maxsize=1)
def _default_blob_store() -> BlobStore:
    backend = settings.VAULT_STORAGE_BACKEND.lower()
    if backend == "s3":
        return S3BlobStore(settings.S3_BUCKET, settings.AWS_REGION)
    if backend == "memory":
        return MemoryBlobStore()
    return LocalBlobStore(settings.VAULT_LOCAL_DIR)


def get_blob_store() -> BlobStore:
    return _default_blob_store()
