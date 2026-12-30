"""Pages of the English Wikipedia, for readers who do not understand an article in Oderian."""

import re
from urllib.parse import parse_qs, quote, unquote, urlsplit

WIKIPEDIA = "https://en.wikipedia.org/wiki/"
MAX_TITLE = 300  # with a section

_LINK = re.compile(r"(?:https?:)?//|(?:[a-z-]+\.){1,3}org/", re.I)
_HOSTS = {"en.wikipedia.org", "en.m.wikipedia.org", "www.wikipedia.org", "wikipedia.org"}
_NOT_IN_TITLES = re.compile(r"[<>\[\]{}|\x00-\x1f\x7f]")


def _from_link(link: str) -> str:
    """The page title (and #section) in a link to the English Wikipedia; empty for any other link."""
    try:
        url = urlsplit(link if "//" in link[:8] else f"//{link}")
        host = (url.hostname or "").lower()
    except ValueError:
        return ""
    if host not in _HOSTS:
        return ""
    if url.path.startswith("/wiki/"):
        title = unquote(url.path[len("/wiki/"):])
    else:
        title = parse_qs(url.query).get("title", [""])[0]
    section = unquote(url.fragment.split(":~:")[0])  # without a browser's link to highlighted text
    return f"{title}#{section}" if title and section else title


def wikipedia_title(text: str) -> str:
    """The title of a page, from its title or a link to it. ValueError (with a message) if it is neither."""
    text = text.strip()
    if not text:
        return ""
    title = _from_link(text) if _LINK.match(text) else text
    page, _, section = " ".join(title.replace("_", " ").split()).partition("#")
    page, section = page.strip(), section.strip()
    if not page:
        raise ValueError("Give the title of a page on the English Wikipedia, or a link to it (https://en.wikipedia.org/wiki/…).")
    title = f"{page}#{section}" if section else page
    if _NOT_IN_TITLES.search(title) or len(title) > MAX_TITLE:
        raise ValueError(f"“{title[:80]}” cannot be the title of a Wikipedia page.")
    return title


def wikipedia_url(title: str) -> str:
    if not title:
        return ""
    page, _, section = title.replace(" ", "_").partition("#")
    return WIKIPEDIA + quote(page, safe="/:(),") + (f"#{quote(section, safe='/:(),')}" if section else "")
