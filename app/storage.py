"""File storage: bytes go to S3, metadata goes to DynamoDB."""

import logging
import secrets
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import Settings

logger = logging.getLogger(__name__)

# There is no sign-in in 0.1, so every file belongs to one demo owner. With
# authentication this partition key becomes the user's id; nothing else moves.
OWNER_ID = "demo"


@dataclass(frozen=True)
class StoredFile:
    id: str
    name: str
    content_type: str
    size_bytes: int
    uploaded_at: str


def new_file_id(now: float) -> str:
    """32 hex characters that sort by creation time: 48-bit milliseconds + 80 random bits."""
    return f"{int(now * 1000):012x}{secrets.token_hex(10)}"


class FileStore:
    def __init__(self, settings: Settings) -> None:
        self._bucket = settings.bucket
        self._table = settings.table
        # Explicit dummy credentials: boto3 never looks for a real AWS profile.
        common = {
            "endpoint_url": settings.endpoint_url,
            "region_name": settings.region,
            "aws_access_key_id": "test",
            "aws_secret_access_key": "test",  # noqa: S106 - LocalStack placeholder
        }
        limits = {"connect_timeout": 3, "read_timeout": 15, "retries": {"max_attempts": 2}}
        self._s3 = boto3.client(
            "s3", config=Config(s3={"addressing_style": "path"}, **limits), **common
        )
        self._dynamodb = boto3.client("dynamodb", config=Config(**limits), **common)

    def check(self) -> None:
        """Raise if either backing service is unreachable or not provisioned."""
        self._s3.head_bucket(Bucket=self._bucket)
        self._dynamodb.describe_table(TableName=self._table)

    def save(self, name: str, content_type: str, size_bytes: int, body: BinaryIO) -> StoredFile:
        now = time.time()
        stored = StoredFile(
            id=new_file_id(now),
            name=name,
            content_type=content_type,
            size_bytes=size_bytes,
            uploaded_at=datetime.fromtimestamp(now, UTC).isoformat(timespec="milliseconds"),
        )
        key = self._object_key(stored.id)
        self._s3.put_object(Bucket=self._bucket, Key=key, Body=body, ContentType=content_type)
        try:
            self._dynamodb.put_item(TableName=self._table, Item=self._to_item(stored))
        except Exception:
            # S3 and DynamoDB share no transaction, so undo the first write by hand.
            try:
                self._s3.delete_object(Bucket=self._bucket, Key=key)
            except Exception:
                logger.exception("Could not remove orphaned object %s", key)
            raise
        return stored

    def list(self, limit: int, cursor: str | None = None) -> tuple[list[StoredFile], str | None]:
        """Newest first. The cursor is the id of the last file on the previous page."""
        query = {
            "TableName": self._table,
            "KeyConditionExpression": "owner_id = :owner",
            "ExpressionAttributeValues": {":owner": {"S": OWNER_ID}},
            "ScanIndexForward": False,
            "Limit": limit,
        }
        if cursor:
            query["ExclusiveStartKey"] = self._key(cursor)
        page = self._dynamodb.query(**query)
        last_key = page.get("LastEvaluatedKey")
        return (
            [self._from_item(item) for item in page["Items"]],
            last_key["file_id"]["S"] if last_key else None,
        )

    def open(self, file_id: str) -> tuple[StoredFile, Iterator[bytes]] | None:
        """Return metadata and a byte stream, or None if either half is missing."""
        found = self._dynamodb.get_item(TableName=self._table, Key=self._key(file_id))
        if "Item" not in found:
            return None
        try:
            obj = self._s3.get_object(Bucket=self._bucket, Key=self._object_key(file_id))
        except ClientError as error:
            if error.response["Error"]["Code"] == "NoSuchKey":
                logger.warning("Metadata exists but object is missing: %s", file_id)
                return None
            raise
        return self._from_item(found["Item"]), self._stream(obj["Body"])

    @staticmethod
    def _stream(body) -> Iterator[bytes]:
        with body:
            yield from body.iter_chunks(64 * 1024)

    @staticmethod
    def _object_key(file_id: str) -> str:
        # The user's file name is never part of the key.
        return f"files/{file_id}"

    @staticmethod
    def _key(file_id: str) -> dict:
        return {"owner_id": {"S": OWNER_ID}, "file_id": {"S": file_id}}

    @classmethod
    def _to_item(cls, stored: StoredFile) -> dict:
        return {
            **cls._key(stored.id),
            "name": {"S": stored.name},
            "content_type": {"S": stored.content_type},
            "size_bytes": {"N": str(stored.size_bytes)},
            "uploaded_at": {"S": stored.uploaded_at},
        }

    @staticmethod
    def _from_item(item: dict) -> StoredFile:
        return StoredFile(
            id=item["file_id"]["S"],
            name=item["name"]["S"],
            content_type=item["content_type"]["S"],
            size_bytes=int(item["size_bytes"]["N"]),
            uploaded_at=item["uploaded_at"]["S"],
        )
