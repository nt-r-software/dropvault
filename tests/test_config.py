import pytest

from app.config import Settings


@pytest.mark.parametrize(
    "url", ["http://localhost:4566", "http://127.0.0.1:4566", "http://localstack:4566"]
)
def test_accepts_local_endpoints(url):
    assert Settings(endpoint_url=url).endpoint_url == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        "https://s3.eu-west-1.amazonaws.com",
        "http://localhost.example.com:4566",
        "http://localhost@example.com",
        "http://localhost:4566\n",
        "http://169.254.169.254",
    ],
)
def test_refuses_anything_else(url):
    with pytest.raises(ValueError, match="Refusing to start"):
        Settings(endpoint_url=url)


def test_environment_cannot_bypass_the_guard(monkeypatch):
    monkeypatch.setenv("DROPVAULT_ENDPOINT_URL", "https://dynamodb.eu-west-1.amazonaws.com")
    with pytest.raises(ValueError, match="Refusing to start"):
        Settings.from_env()
