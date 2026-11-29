"""Private bucket for résumé files (Cloudflare R2, S3-compatible).

Nothing here makes a file public: reading and writing need the API keys, and the browser only ever gets short-lived
signed links (an upload link for one exact file size and type, or a download link that forces "save as").

boto3 is imported lazily, so routes that do not touch files pay nothing at cold start.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.core.config import settings


class StorageError(Exception):
    """The bucket could not be reached or refused the request."""


@dataclass(frozen=True)
class SignedUpload:
    url: str
    headers: dict[str, str]


class ResumeStorage(Protocol):
    def signed_upload(self, key: str, content_type: str, size: int, expires_in: int) -> SignedUpload: ...

    def signed_download(self, key: str, file_name: str, content_type: str, expires_in: int, inline: bool = False) -> str:
        """inline=True: the browser shows the file (in a frame or an <img>) instead of downloading it."""

    def read(self, key: str, max_bytes: int) -> bytes | None:
        """The object's bytes, or None if it does not exist. Raises StorageError if it is larger than max_bytes."""

    def write(self, key: str, data: bytes, content_type: str) -> None: ...

    def delete(self, key: str) -> None:
        """Deleting a key that does not exist is not an error."""

    def delete_prefix(self, prefix: str) -> int:
        """Deletes every object whose key starts with prefix; returns how many were deleted."""


class ObjectTooLarge(StorageError):
    pass


def _content_disposition(file_name: str, inline: bool = False) -> str:
    # ASCII fallback plus the UTF-8 name (RFC 6266), so "currículo.pdf" keeps its accent.
    import unicodedata
    from urllib.parse import quote

    plain = unicodedata.normalize("NFKD", file_name)
    ascii_name = plain.encode("ascii", "ignore").decode("ascii").replace('"', "").replace("\\", "") or "curriculo"
    disposition = "inline" if inline else "attachment"
    return f"{disposition}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(file_name)}"


class S3ResumeStorage:
    def __init__(self, endpoint_url: str, bucket: str, region: str, access_key_id: str, secret_access_key: str) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region or "auto",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=Config(
                signature_version="s3v4",
                # R2 does not need (and older R2 versions rejected) the checksums newer boto3 adds by default.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                connect_timeout=5,
                read_timeout=20,
                retries={"max_attempts": 2},
            ),
        )

    def signed_upload(self, key: str, content_type: str, size: int, expires_in: int) -> SignedUpload:
        # Content-Type and Content-Length are part of the signature: the bucket refuses any other type or size.
        url = self.client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type, "ContentLength": size},
            ExpiresIn=expires_in,
        )
        return SignedUpload(url=url, headers={"Content-Type": content_type})

    def signed_download(self, key: str, file_name: str, content_type: str, expires_in: int, inline: bool = False) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": _content_disposition(file_name, inline),
                "ResponseContentType": content_type,
            },
            ExpiresIn=expires_in,
        )

    def read(self, key: str, max_bytes: int) -> bytes | None:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404", "NotFound"):
                return None
            raise StorageError(str(error)) from error
        except BotoCoreError as error:
            raise StorageError(str(error)) from error
        body = response["Body"]
        try:
            if int(response.get("ContentLength") or 0) > max_bytes:
                raise ObjectTooLarge(key)
            data = body.read(max_bytes + 1)
        except (BotoCoreError, OSError) as error:
            raise StorageError(str(error)) from error
        finally:
            body.close()
        if len(data) > max_bytes:
            raise ObjectTooLarge(key)
        return data

    def write(self, key: str, data: bytes, content_type: str) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)
        except (BotoCoreError, ClientError) as error:
            raise StorageError(str(error)) from error

    def delete(self, key: str) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (BotoCoreError, ClientError) as error:
            raise StorageError(str(error)) from error

    def delete_prefix(self, prefix: str) -> int:
        from botocore.exceptions import BotoCoreError, ClientError

        deleted = 0
        try:
            for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix):
                for item in page.get("Contents", []):
                    self.client.delete_object(Bucket=self.bucket, Key=item["Key"])
                    deleted += 1
        except (BotoCoreError, ClientError) as error:
            raise StorageError(str(error)) from error
        return deleted


@lru_cache(maxsize=1)
def _configured_storage(endpoint_url: str, bucket: str, region: str, access_key_id: str, secret_access_key: str) -> S3ResumeStorage:
    return S3ResumeStorage(endpoint_url, bucket, region, access_key_id, secret_access_key)


def upload_enabled() -> bool:
    """Whether the bucket is configured (cheap: does not create the client)."""
    return settings.resume_storage_enabled


def get_resume_storage() -> ResumeStorage | None:
    """The configured bucket, or None when the STORAGE_* variables are not set (upload off)."""
    if not settings.resume_storage_enabled:
        return None
    return _configured_storage(
        settings.STORAGE_ENDPOINT_URL.strip(),
        settings.STORAGE_BUCKET.strip(),
        settings.STORAGE_REGION.strip(),
        settings.STORAGE_ACCESS_KEY_ID.strip(),
        settings.STORAGE_SECRET_ACCESS_KEY.strip(),
    )
