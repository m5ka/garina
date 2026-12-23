"""Text helpers for articles: addresses, the pictures a body uses, plain-text excerpts."""

import re

from dictionary.text import normalise

SLUG_LENGTH = 120
# Addresses the app uses itself: /wiki/new, /wiki/all, /wiki/category/<name>
RESERVED_SLUGS = {"new", "all", "category"}


def slugify(title: str) -> str:
    """“Wadgarinas Urdabāgs” → wadgarinas-urdabags: lower case, dashes, no length marks or other
    accents. Keep in step with frontend/src/lib/slug.js."""
    plain = re.sub(r"['’‘ʼ]", "", normalise(title.lower()))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:SLUG_LENGTH].strip("-")


# (repeats are bounded, so that no text takes long to go through)
_PICTURE = re.compile(r"!\[(?:\\.|[^\[\]\\]|\[[^\[\]]{0,200}\]){0,1000}\]\(\s*picture:(\d{1,9})\b")


def picture_ids(body: str) -> list[int]:
    """The library pictures shown in an article: ![caption](picture:12)."""
    return list(dict.fromkeys(int(m) for m in _PICTURE.findall(body or "")))


_IMAGE = re.compile(r"!\[(?:\\.|[^\[\]\\]|\[[^\[\]]{0,200}\]){0,1000}\]\([^)]{0,2000}\)")
_LINK = re.compile(r"\[((?:\\.|[^\[\]\\]|\[[^\[\]]{0,200}\]){0,1000})\]\([^)]{0,2000}\)")
_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)
_TAG = re.compile(r"</?(?:sup|sub|br)\s*/?>", re.I)
_EMPHASIS = re.compile(r"(?<!\\)(\*\*|__|~~|`|\*|(?<!\w)_|_(?!\w))")
_LINE_START = re.compile(r"^\s{0,3}(?:>\s?|[-*+]\s+|\d+[.)]\s+)", re.M)
_RULE = re.compile(r"^[ \t]*(?:[-*_][ \t]*){3,}$", re.M)


def _inline(text: str) -> str:
    text = _LINK.sub(r"\1", _IMAGE.sub("", text))
    return re.sub(r"\\([\\`*_{}\[\]()#+.!~>|-])", r"\1", _EMPHASIS.sub("", _TAG.sub(" ", text)))


def plain_text(body: str) -> str:
    """The words of an article without its Markdown, for searching."""
    text = _LINE_START.sub("", _RULE.sub("", re.sub(r"^#{1,6}\s+", "", body or "", flags=re.M)))
    return " ".join(_inline(text).split())


def excerpt(body: str, limit: int = 240) -> str:
    """The start of the article's first paragraph (not a heading, list, table or picture)."""
    text = _FENCE.sub("", (body or "").replace("\r\n", "\n"))
    for block in re.split(r"\n\s*\n", text):
        # a heading may stand directly above its paragraph
        block = re.sub(r"\A(?:\s{0,3}#{1,6}[^\n]*(?:\n|\Z))+", "", block)
        if re.match(r"\s*(#|\||[-*+]\s|\d+[.)]\s)", block) or _RULE.fullmatch(block.strip()):
            continue
        words = " ".join(_inline(_LINE_START.sub("", block)).split())
        if not words:
            continue
        if len(words) <= limit:
            return words
        return words[:limit].rsplit(" ", 1)[0].rstrip(" ,;:–-") + "…"
    return ""
