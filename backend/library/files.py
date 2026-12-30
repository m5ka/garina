"""PDFs of works: checking, storing and serving them.

Unlike pictures they are kept as they were uploaded, so only editors can add them, and they are
always served as application/pdf (with nosniff). The site shows them with its own reader
(frontend/src/components/PdfReader.vue), which fetches them in parts.
Files are named after a random hex string and never change: a new version is a new file.
"""

import datetime as dt
import re
import secrets
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.utils import timezone

from .models import Document

MAX_BYTES = 25 * 1024 * 1024  # keep in step with frontend/Caddyfile (@document) and lib/documents.js
UNUSED_FOR = dt.timedelta(days=1)


class DocumentError(ValueError):
    pass


def folder() -> Path:
    path = Path(settings.GARINA_DOCUMENTS_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def path_for(name: str) -> Path:
    return folder() / f"{name}.pdf"


def url_for(name: str) -> str:
    return f"/api/work-files/{name}.pdf"


def store_upload(upload, *, user=None) -> Document:
    if upload.size > MAX_BYTES:
        raise DocumentError(f"The file is too large (at most {MAX_BYTES // (1024 * 1024)} MB).")
    if not upload.read(5) == b"%PDF-":
        raise DocumentError("That file is not a PDF.")
    upload.seek(0)
    _clear_unused()
    name = secrets.token_hex(16)
    partial = folder() / f"{name}.partial"
    with partial.open("wb") as out:
        for chunk in upload.chunks():
            out.write(chunk)
    partial.replace(path_for(name))
    filename = " ".join((upload.name or "").split())[-200:] or "document.pdf"
    return Document.objects.create(name=name, filename=filename, size=upload.size, uploaded_by=user)


_RANGE = re.compile(r"bytes=(\d{0,15})-(\d{0,15})")


def byte_range(header: str, size: int) -> range | None:
    """The part of a file a Range header asks for: empty if there is no such part, None for all of
    it (also for several parts at once, which a server may answer with the whole)."""
    match = _RANGE.fullmatch(header.strip())
    if not match or not (match[1] or match[2]):
        return None
    if not match[1]:  # the last so many bytes
        return range(max(0, size - int(match[2])), size)
    start, end = int(match[1]), int(match[2]) if match[2] else size - 1
    if end < start and match[2]:
        return None  # nonsense, to be ignored
    return range(start, min(end + 1, size)) if start < size else range(0)


def read_part(path: Path, part: range, chunk: int = 64 * 1024):
    with path.open("rb") as file:
        file.seek(part.start)
        left = len(part)
        while left and (data := file.read(min(chunk, left))):
            left -= len(data)
            yield data


def file_response(request, path: Path, content_type: str, filename: str = ""):
    """A file that never changes, or the part of it that is asked for: the site's PDF reader fetches
    only what the pages being read need, and Safari plays audio only from a server that can do this."""
    size = path.stat().st_size
    part = byte_range(request.headers.get("Range", ""), size)
    if part is None:
        response = FileResponse(path.open("rb"), content_type=content_type, filename=filename)
    elif not part:
        response = HttpResponse(status=416)
        response["Content-Range"] = f"bytes */{size}"
        return response
    else:
        response = StreamingHttpResponse(read_part(path, part), status=206, content_type=content_type)
        response["Content-Length"] = len(part)
        response["Content-Range"] = f"bytes {part.start}-{part.stop - 1}/{size}"
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "public, max-age=31536000, immutable"  # the name never changes
    return response


def delete(document: Document) -> None:
    path_for(document.name).unlink(missing_ok=True)
    document.delete()


def _clear_unused() -> None:
    """Files uploaded in an editor that was then left without saving."""
    for document in Document.objects.filter(work=None, uploaded_at__lt=timezone.now() - UNUSED_FOR):
        delete(document)


def serialize(document: Document | None) -> dict | None:
    if document is None:
        return None
    return {"id": document.id, "url": url_for(document.name), "filename": document.filename, "size": document.size}
