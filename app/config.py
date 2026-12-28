"""Settings, including the guard that keeps DropVault 0.1 off real AWS."""

import os
import re
from dataclasses import dataclass

# Same rule as the `localstack_endpoint` validation in infra/variables.tf.
LOCAL_ENDPOINT = re.compile(r"http://(localhost|127\.0\.0\.1|localstack)(:[0-9]+)?")


@dataclass(frozen=True)
class Settings:
    endpoint_url: str = "http://localhost:4566"
    bucket: str = "dropvault-local-files"
    table: str = "dropvault-local-metadata"
    region: str = "eu-west-1"
    max_upload_bytes: int = 10 * 1024 * 1024

    def __post_init__(self) -> None:
        if not LOCAL_ENDPOINT.fullmatch(self.endpoint_url):
            raise ValueError(
                f"Refusing to start: {self.endpoint_url!r} is not a local endpoint. "
                "DropVault 0.1 only talks to LocalStack."
            )

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            endpoint_url=os.getenv("DROPVAULT_ENDPOINT_URL", cls.endpoint_url),
            bucket=os.getenv("DROPVAULT_BUCKET", cls.bucket),
            table=os.getenv("DROPVAULT_TABLE", cls.table),
        )
