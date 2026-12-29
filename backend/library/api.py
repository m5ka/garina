import re

from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from ninja import File, Router
from ninja.errors import HttpError
from ninja.files import UploadedFile

from accounts.security import editor_auth
from wiki.text import excerpt, picture_ids

from . import files
from .models import Page, Work
from .schemas import DocumentOut, PageIn, PageOut, WorkIn, WorkOut, WorkSummary
from .services import delete_work, find_page, list_works, pictures_of, save_page, save_work, serialize_page, serialize_work

router = Router(tags=["pages and works"])


def _page(slug: str) -> Page:
    page = find_page(slug)
    if page is None:
        raise HttpError(404, "There is no page at this address.")
    return page


def _work(slug: str) -> Work:
    work = Work.objects.select_related("document").filter(slug=slug).first()
    if work is None:
        raise HttpError(404, "There is no work at this address.")
    return work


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


# --- link previews (see dictionary.share): always answer, with the site's tags for what is not there

def _head(request, text, **where) -> HttpResponse:
    from dictionary import share
    from dictionary.api import _site_base

    base = _site_base(request)
    if text is None:
        tags = share.head_tags(base=base)
    else:
        preface = getattr(text, "preface", "")
        order = picture_ids(f"{preface}\n\n{text.body}")
        picture = min(pictures_of(text), key=lambda p: order.index(p.id) if p.id in order else len(order), default=None)
        tags = share.text_head_tags(base=base, title=text.title, picture=picture,
                                    description=text.summary or excerpt(preface) or excerpt(text.body[:20_000]), **where)
    response = HttpResponse(tags, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response


@router.get("/share/head/page/{slug}", include_in_schema=False)
def share_head_page(request, slug: str):
    return _head(request, find_page(slug), path=f"/{slug}")


@router.get("/share/head/work/{slug}", include_in_schema=False)
def share_head_work(request, slug: str):
    return _head(request, Work.objects.filter(slug=slug).first(), path=f"/works/{slug}", section="Works")
