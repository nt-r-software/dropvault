import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage import FileStore, new_file_id

UNKNOWN_ID = "0" * 32


def objects(aws):
    return aws["s3"].list_objects_v2(Bucket=Settings.bucket).get("Contents", [])


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "version": "0.1.0"}


def test_list_starts_empty(client):
    assert client.get("/api/files").json() == {"files": [], "next_cursor": None}


@pytest.mark.parametrize("content", [b"", b"hello", bytes(range(256)) * 1000])
def test_round_trip_preserves_bytes(client, upload, content):
    stored = upload("data.bin", content, "application/octet-stream")
    assert stored["size_bytes"] == len(content)

    response = client.get(f"/api/files/{stored['id']}/download")
    assert response.status_code == 200
    assert response.content == content


def test_each_half_lands_in_its_own_service(aws, upload):
    stored = upload("notes.txt")
    assert [o["Key"] for o in objects(aws)] == [f"files/{stored['id']}"]
    items = aws["dynamodb"].scan(TableName=Settings.table)["Items"]
    assert [i["name"]["S"] for i in items] == ["notes.txt"]


def test_lists_newest_first_across_pages(client, upload, monkeypatch):
    clock = iter(range(1_700_000_000, 1_700_000_100))
    monkeypatch.setattr("app.storage.time.time", lambda: next(clock))
    for n in range(5):
        upload(f"{n}.txt")
    monkeypatch.undo()

    names, cursor = [], None
    for _ in range(5):
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get("/api/files", params=params).json()
        names += [f["name"] for f in page["files"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert names == ["4.txt", "3.txt", "2.txt", "1.txt", "0.txt"]


def test_ids_sort_by_time():
    assert new_file_id(1_700_000_000.001) < new_file_id(1_700_000_000.002)


@pytest.mark.parametrize(
    ("sent", "saved"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\report.pdf", "report.pdf"),
        ("informe año 2026.txt", "informe año 2026.txt"),
        ("<img src=x onerror=alert(1)>.txt", "<img src=x onerror=alert(1)>.txt"),
        ("a" * 300, "a" * 200),
    ],
)
def test_file_names_are_cleaned(upload, sent, saved):
    assert upload(sent)["name"] == saved


def test_rejects_a_name_with_nothing_left(client):
    response = client.post("/api/files", files={"file": ("folder/", b"x")})
    assert response.status_code == 422


def test_download_cannot_run_in_the_page(client, upload):
    stored = upload("año; 1.html", b"<script>alert(1)</script>", "text/html")
    headers = client.get(f"/api/files/{stored['id']}/download").headers
    assert headers["content-disposition"] == "attachment; filename*=UTF-8''a%C3%B1o%3B%201.html"
    assert headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in headers["content-security-policy"]


def test_invalid_content_type_falls_back(upload):
    assert upload(content_type="not a type")["content_type"] == "application/octet-stream"


def test_size_limit(fake_aws, aws):
    limit = 1024 * 1024
    client = TestClient(create_app(Settings(endpoint_url=fake_aws, max_upload_bytes=limit)))

    def post(size):
        return client.post("/api/files", files={"file": ("big.bin", b"x" * size)})

    assert post(limit).status_code == 201
    just_over, far_over = post(limit + 1), post(limit * 2)
    assert just_over.status_code == far_over.status_code == 413
    assert far_over.json() == {"detail": "Files can be up to 1 MB."}
    assert len(objects(aws)) == 1


def test_upload_must_declare_its_length(client):
    response = client.post("/api/files", content=iter([b"chunk"]))
    assert response.status_code == 411


def test_unknown_and_malformed_ids(client):
    assert client.get(f"/api/files/{UNKNOWN_ID}/download").status_code == 404
    assert client.get("/api/files/not-an-id/download").status_code == 422
    assert client.get("/api/files", params={"cursor": "nope"}).status_code == 422


def test_missing_object_is_a_404(client, aws, upload):
    stored = upload()
    aws["s3"].delete_object(Bucket=Settings.bucket, Key=f"files/{stored['id']}")
    assert client.get(f"/api/files/{stored['id']}/download").status_code == 404


def test_failed_metadata_write_leaves_no_orphan(fake_aws, aws, monkeypatch):
    store = FileStore(Settings(endpoint_url=fake_aws))
    monkeypatch.setattr("app.main.FileStore", lambda _: store)

    def fail(**_):
        raise ClientError({"Error": {"Code": "InternalServerError"}}, "PutItem")

    monkeypatch.setattr(store._dynamodb, "put_item", fail)
    client = TestClient(create_app(Settings(endpoint_url=fake_aws)))
    assert client.post("/api/files", files={"file": ("a.txt", b"x")}).status_code == 503
    assert objects(aws) == []


def test_storage_outage_is_a_503(fake_aws, monkeypatch):
    def fail(*_):
        raise EndpointConnectionError(endpoint_url="http://localhost:4566")

    monkeypatch.setattr(FileStore, "list", fail)
    response = TestClient(create_app(Settings(endpoint_url=fake_aws))).get("/api/files")
    assert response.status_code == 503
    assert "LocalStack" in response.json()["detail"]


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("/", "Your files"),
        ("/how-it-works", "Follow a file"),
        ("/static/app.js", "uploadFiles"),
        ("/static/how-it-works.js", "selectFlow"),
        ("/static/styles.css", "--bytes"),
    ],
)
def test_pages_and_assets_are_served(client, path, text):
    response = client.get(path)
    assert response.status_code == 200
    assert text in response.text
