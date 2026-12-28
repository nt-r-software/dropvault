"""HTTP layer: the JSON API and the two web pages."""

import logging
import re
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException, Query, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import Settings
from app.storage import FileStore

logger = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static"
FILE_ID = r"^[0-9a-f]{32}$"
CONTENT_TYPE = re.compile(r"[a-z0-9][a-z0-9!#$&^_.+-]*/[a-z0-9][a-z0-9!#$&^_.+-]*")
MULTIPART_OVERHEAD = 64 * 1024
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def clean_filename(raw: str | None) -> str:
    """Drop any path and unprintable characters. Returns "" if nothing usable is left."""
    base = re.split(r"[/\\]", raw or "")[-1]
    return "".join(c for c in base if c.isprintable()).strip()[:200]


def clean_content_type(raw: str | None) -> str:
    value = (raw or "").split(";")[0].strip().lower()
    return value if CONTENT_TYPE.fullmatch(value) else "application/octet-stream"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    store = FileStore(settings)
    too_large = f"Files can be up to {settings.max_upload_bytes // (1024 * 1024)} MB."
    app = FastAPI(title="DropVault", version=__version__, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def guard_and_headers(request: Request, call_next):
        # Reject oversized uploads from the declared length, before reading the body.
        response = None
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdecimal():
                response = JSONResponse({"detail": "Content-Length is required."}, 411)
            elif int(length) > settings.max_upload_bytes + MULTIPART_OVERHEAD:
                response = JSONResponse({"detail": too_large}, 413)
        response = response or await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.exception_handler(ClientError)
    @app.exception_handler(BotoCoreError)
    async def storage_unavailable(_: Request, error: Exception):
        logger.error("Storage call failed: %s", error)
        return JSONResponse(
            {"detail": "Storage is not available. Check that LocalStack is running."}, 503
        )

    @app.get("/api/health")
    def health():
        store.check()
        return {"status": "ok", "version": __version__}

    @app.get("/api/files")
    def list_files(
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        cursor: Annotated[str | None, Query(pattern=FILE_ID)] = None,
    ):
        files, next_cursor = store.list(limit, cursor)
        return {"files": files, "next_cursor": next_cursor}

    @app.post("/api/files", status_code=201)
    def upload_file(file: UploadFile):
        name = clean_filename(file.filename)
        if not name:
            raise HTTPException(422, "The file needs a name.")
        if file.size > settings.max_upload_bytes:
            raise HTTPException(413, too_large)
        return store.save(name, clean_content_type(file.content_type), file.size, file.file)

    @app.get("/api/files/{file_id}/download")
    def download_file(file_id: Annotated[str, PathParam(pattern=FILE_ID)]):
        found = store.open(file_id)
        if found is None:
            raise HTTPException(404, "File not found.")
        stored, chunks = found
        encoded_name = quote(stored.name, safe="")
        return StreamingResponse(
            chunks,
            headers={
                # Set directly so Starlette does not append a charset to text files.
                "Content-Type": stored.content_type,
                "Content-Length": str(stored.size_bytes),
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}",
            },
        )

    @app.get("/", include_in_schema=False)
    def files_page():
        return FileResponse(STATIC / "index.html")

    @app.get("/how-it-works", include_in_schema=False)
    def how_it_works_page():
        return FileResponse(STATIC / "how-it-works.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
