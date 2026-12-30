import re

from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from ninja import File, Router
from ninja.errors import HttpError
from ninja.files import UploadedFile

from accounts.security import editor_auth

from . import files
from .models import Author, Page, Work
from .schemas import AuthorIn, AuthorOut, AuthorSummary, DocumentOut, PageIn, PageOut, WorkIn, WorkOut, WorkSummary
from .services import (
    delete_author, delete_work, find_page, list_authors, list_works, save_author, save_page, save_work, serialize_author,
    serialize_page, serialize_work,
)

router = Router(tags=["pages and works"])


def _page(slug: str) -> Page:
    page = find_page(slug)
    if page is None:
        raise HttpError(404, "There is no page at this address.")
    return page


def _work(slug: str) -> Work:
    work = Work.objects.select_related("document", "author", "translator").filter(slug=slug).first()
    if work is None:
        raise HttpError(404, "There is no work at this address.")
    return work


def _author(slug: str) -> Author:
    author = Author.objects.filter(slug=slug).first()
    if author is None:
        raise HttpError(404, "There is no author at this address.")
    return author


@router.get("/pages/{slug}", response=PageOut)
def get_page(request, slug: str):
    return serialize_page(_page(slug))


@router.put("/pages/{slug}", response=PageOut, auth=editor_auth)
def update_page(request, slug: str, data: PageIn):
    return serialize_page(save_page(_page(slug), data, user=request.auth))


@router.get("/works", response=list[WorkSummary])
def works(request):
    return list_works()


@router.post("/works", response={201: WorkOut}, auth=editor_auth)
def create_work(request, data: WorkIn):
    return 201, serialize_work(save_work(data, user=request.auth))


@router.get("/works/{slug}", response=WorkOut)
def get_work(request, slug: str):
    return serialize_work(_work(slug))


@router.put("/works/{slug}", response=WorkOut, auth=editor_auth)
def update_work(request, slug: str, data: WorkIn):
    return serialize_work(save_work(data, user=request.auth, work=_work(slug)))


@router.delete("/works/{slug}", response={204: None}, auth=editor_auth)
def remove_work(request, slug: str):
    delete_work(_work(slug), user=request.auth)
    return 204, None


# --- authors and translators

@router.get("/authors", response=list[AuthorSummary])
def authors(request):
    return list_authors()


@router.post("/authors", response={201: AuthorOut}, auth=editor_auth)
def create_author(request, data: AuthorIn):
    return 201, serialize_author(save_author(data, user=request.auth))


@router.get("/authors/{slug}", response=AuthorOut)
def get_author(request, slug: str):
    return serialize_author(_author(slug))


@router.put("/authors/{slug}", response=AuthorOut, auth=editor_auth)
def update_author(request, slug: str, data: AuthorIn):
    return serialize_author(save_author(data, user=request.auth, author=_author(slug)))


@router.delete("/authors/{slug}", response={204: None}, auth=editor_auth)
def remove_author(request, slug: str):
    delete_author(_author(slug), user=request.auth)
    return 204, None


# --- PDFs

@router.post("/work-files", response={201: DocumentOut}, auth=editor_auth)
def upload_document(request, file: UploadedFile = File(...)):
    """Upload a PDF; saving a work with its id then makes it that work's."""
    try:
        return 201, files.serialize(files.store_upload(file, user=request.auth))
    except files.DocumentError as e:
        raise HttpError(400, str(e)) from None


_FILE = re.compile(r"([0-9a-f]{32})\.pdf")


@router.get("/work-files/{filename}", include_in_schema=False)
def document_file(request, filename: str):
    match = _FILE.fullmatch(filename)
    if not match:
        raise Http404
    path = files.path_for(match[1])
    work = Work.objects.filter(document__name=match[1]).only("slug").first()
    if not path.is_file():
        raise Http404
    size = path.stat().st_size
    part = files.byte_range(request.headers.get("Range", ""), size)
    if part is None:
        response = FileResponse(path.open("rb"), content_type="application/pdf",
                                filename=f"{work.slug if work else 'document'}.pdf")
    elif not part:
        response = HttpResponse(status=416)
        response["Content-Range"] = f"bytes */{size}"
        return response
    else:  # the site's reader fetches only what the pages being read need
        response = StreamingHttpResponse(files.read_part(path, part), status=206, content_type="application/pdf")
        response["Content-Length"] = len(part)
        response["Content-Range"] = f"bytes {part.start}-{part.stop - 1}/{size}"
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "public, max-age=31536000, immutable"  # the name never changes
    response["X-Content-Type-Options"] = "nosniff"
    return response
