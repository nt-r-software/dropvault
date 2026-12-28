import boto3
import httpx
import pytest
from fastapi.testclient import TestClient
from moto.server import ThreadedMotoServer

from app.config import Settings
from app.main import create_app


@pytest.fixture(scope="session")
def fake_aws():
    """A fake AWS over HTTP on a free local port, so the app runs unmodified."""
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0)
    server.start()
    host, port = server.get_host_and_port()
    yield f"http://{host}:{port}"
    server.stop()


@pytest.fixture
def aws(fake_aws):
    """Fresh, empty bucket and table for each test."""
    options = {
        "endpoint_url": fake_aws,
        "region_name": Settings.region,
        "aws_access_key_id": "test",
        "aws_secret_access_key": "test",
    }
    s3 = boto3.client("s3", **options)
    dynamodb = boto3.client("dynamodb", **options)
    s3.create_bucket(
        Bucket=Settings.bucket,
        CreateBucketConfiguration={"LocationConstraint": Settings.region},
    )
    dynamodb.create_table(
        TableName=Settings.table,
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[
            {"AttributeName": "owner_id", "KeyType": "HASH"},
            {"AttributeName": "file_id", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "owner_id", "AttributeType": "S"},
            {"AttributeName": "file_id", "AttributeType": "S"},
        ],
    )
    yield {"s3": s3, "dynamodb": dynamodb}

    httpx.post(f"{fake_aws}/moto-api/reset", trust_env=False).raise_for_status()


@pytest.fixture
def client(fake_aws, aws):
    with TestClient(create_app(Settings(endpoint_url=fake_aws))) as test_client:
        yield test_client


@pytest.fixture
def upload(client):
    def _upload(name="notes.txt", content=b"hello", content_type="text/plain"):
        response = client.post("/api/files", files={"file": (name, content, content_type)})
        assert response.status_code == 201, response.text
        return response.json()

    return _upload
