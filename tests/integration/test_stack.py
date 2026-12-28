"""Checks the running stack: app, LocalStack and the resources Terraform made."""

import boto3
import httpx
import pytest

from app.config import Settings

pytestmark = pytest.mark.integration
APP = "http://localhost:8000"
AWS = {
    "endpoint_url": "http://localhost:4566",
    "region_name": Settings.region,
    "aws_access_key_id": "test",
    "aws_secret_access_key": "test",
}


def test_round_trip_through_the_real_stack():
    content = bytes(range(256)) * 4096  # 1 MiB
    uploaded = httpx.post(f"{APP}/api/files", files={"file": ("integration.bin", content)})
    assert uploaded.status_code == 201
    file_id = uploaded.json()["id"]

    assert file_id in [f["id"] for f in httpx.get(f"{APP}/api/files").json()["files"]]
    assert httpx.get(f"{APP}/api/files/{file_id}/download").content == content

    head = boto3.client("s3", **AWS).head_object(Bucket=Settings.bucket, Key=f"files/{file_id}")
    assert head["ServerSideEncryption"] == "AES256"


def test_terraform_made_the_bucket_private():
    block = boto3.client("s3", **AWS).get_public_access_block(Bucket=Settings.bucket)
    assert all(block["PublicAccessBlockConfiguration"].values())


def test_terraform_made_the_expected_table():
    table = boto3.client("dynamodb", **AWS).describe_table(TableName=Settings.table)["Table"]
    assert [k["AttributeName"] for k in table["KeySchema"]] == ["owner_id", "file_id"]
    assert table["BillingModeSummary"]["BillingMode"] == "PAY_PER_REQUEST"
