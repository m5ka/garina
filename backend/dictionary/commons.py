"""Importing a picture from Wikimedia Commons, with its author, licence and source.

The file is downloaded once (Commons scales it to 1600 px for us, which also turns SVG or TIFF
files into PNG or JPEG) and kept in the library like an upload; visitors never contact
Wikimedia. The credit comes from the file page's structured data (the `extmetadata` of the
API's imageinfo). Only files on Commons itself are accepted: a File: page on a Wikipedia may be
a non-free one, used there under fair use.
"""

import html
import json
import re
from html.parser import HTMLParser
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlparse
from urllib.request import Request, urlopen

from . import pictures, wiktionary

API = "https://commons.wikimedia.org/w/api.php"
PAGE = "https://commons.wikimedia.org/wiki/"
# where Wikimedia serves files and their scaled copies: nothing else is downloaded
FILE_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}
WIDTH = pictures.LARGE


class CommonsError(ValueError):
    pass


def file_title(text: str) -> str:
    """“File:Hyoscyamus niger.jpg” from a Commons (or Wikipedia) file page link, an
    upload.wikimedia.org address, or the name itself."""
    text = text.strip()
    if not text:
        raise CommonsError("Paste the link to a file on Wikimedia Commons.")
    if re.match(r"https?://", text):
        url = urlparse(text)
        host = url.hostname or ""
        if host in FILE_HOSTS:
            parts = [unquote(p) for p in url.path.split("/") if p]
            # /wikipedia/commons/a/ab/Name.jpg, or …/thumb/a/ab/Name.jpg/800px-Name.jpg
            name = parts[parts.index("thumb") + 3] if "thumb" in parts else parts[-1]
        elif host.endswith(".wikimedia.org") or host.endswith(".wikipedia.org") or host.endswith(".wiktionary.org"):
            path = unquote(url.path)
            match = re.search(r"/wiki/([^#?]+)", path) or re.search(r"[?&]title=([^&#]+)", unquote(url.query))
            name = match[1] if match else ""
            if url.fragment.startswith("/media/"):  # a Wikipedia page's picture viewer
                name = unquote(url.fragment[len("/media/"):])
        else:
            raise CommonsError("That is not a Wikimedia link.")
    else:
        name = text
    name = re.sub(r"^(File|Image|Datei|Fichier|Archivo|Plik|Bestand):", "", name.replace("_", " "), flags=re.I).strip()
    if not name or "/" in name:
        raise CommonsError("Paste the link to a file page on Commons (…/wiki/File:…).")
    return f"File:{name}"


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1
        elif tag in ("br", "p", "div", "li"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("style", "script") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(value: str, limit: int) -> str:
    """Commons' metadata is HTML (“<a href=…>Jane Doe</a>”): its text, on one line."""
    parser = _Text()
    parser.feed(html.unescape(value or "") if "<" not in (value or "") else value)
    text = " ".join("".join(parser.parts).split())
    return text[:limit].rstrip()


def _get(url: str, *, limit: int | None = None) -> bytes:
    request = Request(url, headers={"User-Agent": wiktionary.user_agent(), "Accept-Encoding": "identity"})
    try:
        with urlopen(request, timeout=30) as response:
            data = response.read(limit + 1 if limit else -1)
    except HTTPError as e:
        raise CommonsError(f"Wikimedia Commons answered {e.code}; try again later.") from e
    except (URLError, TimeoutError) as e:
        raise CommonsError("Wikimedia Commons could not be reached.") from e
    if limit and len(data) > limit:
        raise CommonsError("The file is too large.")
    return data


def lookup(title: str) -> dict:
    """The file's download address (scaled) and credit details, from the Commons API."""
    params = {"action": "query", "format": "json", "formatversion": "2", "titles": title, "redirects": "1",
              "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": str(WIDTH),
              "iiextmetadatalanguage": "en"}
    try:
        data = json.loads(_get(f"{API}?{urlencode(params)}"))
    except ValueError as e:
        raise CommonsError("Wikimedia Commons sent an answer that could not be read.") from e
    page = (data.get("query", {}).get("pages") or [{}])[0]
    info = (page.get("imageinfo") or [None])[0]
    if page.get("missing") or not info:
        raise CommonsError(f"“{title[5:]}” is not on Wikimedia Commons (files only on a Wikipedia can't be used).")
    if page.get("imagerepository") not in (None, "local"):
        raise CommonsError("That file is not on Wikimedia Commons itself.")
    meta = {k: (v or {}).get("value", "") for k, v in (info.get("extmetadata") or {}).items()}
    real_title = page.get("title", title)
    licence = plain(meta.get("LicenseShortName") or meta.get("UsageTerms", ""), 100)
    return {
        "download": info.get("thumburl") or info.get("url"),
        "title": plain(meta.get("ObjectName") or real_title[5:].rsplit(".", 1)[0], 300),
        "description": plain(meta.get("ImageDescription", ""), 1000),
        "author": plain(meta.get("Artist") or meta.get("Credit", ""), 500),
        "licence": licence,
        "licence_url": (meta.get("LicenseUrl") or "").strip()[:500] if re.match(r"https?://", meta.get("LicenseUrl") or "") else "",
        "source_url": PAGE + real_title.replace(" ", "_"),
        "attribution_required": str(meta.get("AttributionRequired", "true")).lower() != "false",
        "restrictions": plain(meta.get("Restrictions", ""), 300),
    }


def import_file(text: str, *, user=None):
    """(picture, new?, warnings) for a Commons link: the library's copy if it has one."""
    from .models import Picture

    title = file_title(text)
    details = lookup(title)
    existing = Picture.objects.filter(source_url=details["source_url"]).first()
    if existing:
        return existing, False, []
    url = urlparse(details["download"] or "")
    if url.scheme != "https" or url.hostname not in FILE_HOSTS:
        raise CommonsError("Commons gave no file to download.")
    data = _get(details["download"], limit=pictures.MAX_BYTES)
    upload = BytesIO(data)
    upload.size = len(data)
    warnings = []
    if not details["licence"]:
        warnings.append("Commons gives no licence for it: check its page before using it.")
    if details["restrictions"]:
        warnings.append(f"Commons notes restrictions: {details['restrictions']}.")
    details.pop("download")
    details.pop("restrictions")
    return pictures.store_upload(upload, user=user, **details), True, warnings
