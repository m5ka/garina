"""Text helpers for articles: addresses, the pictures a body uses, plain-text excerpts."""

import re

from dictionary.text import normalise

SLUG_LENGTH = 120
# Addresses the app uses itself: /wiki/new, /wiki/all, /wiki/category/<name>, and the same for /culture
RESERVED_SLUGS = {"new", "all", "category"}


def slugify(title: str) -> str:
    """“Wadgarinas Urdabāgs” → wadgarinas-urdabags: lower case, dashes, no length marks or other
    accents. Keep in step with frontend/src/lib/slug.js."""
    plain = re.sub(r"['’‘ʼ]", "", normalise(title.lower()))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:SLUG_LENGTH].strip("-")


# (repeats are bounded, so that no text takes long to go through)
_PICTURE = re.compile(r"!\[(?:\\.|[^\[\]\\]|\[[^\[\]]{0,200}\]){0,1000}\]\(\s*picture:(\d{1,9})\b")


def picture_ids(body: str) -> list[int]:
    """The library pictures shown in an article, in order: ![caption](picture:12)."""
    return list(dict.fromkeys(int(m) for m in _PICTURE.findall(body or "")))


_IMAGE = re.compile(r"!\[(?:\\.|[^\[\]\\]|\[[^\[\]]{0,200}\]){0,1000}\]\([^)]{0,2000}\)")
_LINK = re.compile(r"\[((?:\\.|[^\[\]\\]|\[[^\[\]]{0,200}\]){0,1000})\]\([^)]{0,2000}\)")
_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)
_BREAK = re.compile(r"<br\s*/?>", re.I)
# (without a space in their place: H<sub>2</sub>O and H~2~O are both found as H2O)
_SCRIPT_TAG = re.compile(r"</?(?:sup|sub)\s*/?>", re.I)
# H~2~O, x^2^: keep in step with frontend/src/lib/scripts.js
_SCRIPT = re.compile(r"(?<![\\~^])([~^])(?!\1)((?:\\\S|(?!\1)[^\\\s]){1,200})\1(?!\1)")
_EMPHASIS = re.compile(r"(?<!\\)(\*\*|__|~~|`|\*|(?<!\w)_|_(?!\w))")
_LINE_START = re.compile(r"^\s{0,3}(?:>:?\s?|[-*+]\s+|\d+[.)]\s+)", re.M)
# A gloss under a line of a quotation: see frontend/src/lib/interlinear.js
_GLOSS = re.compile(r"^ {0,3}>:[^\n]*(?:\n|\Z)", re.M)
_RULE = re.compile(r"^[ \t]*(?:[-*_][ \t]*){3,}$", re.M)


# An infobox: from “:::infobox Heading” to “:::” (frontend/src/lib/infobox.js reads what is in it)
_BOX_OPEN = re.compile(r":::[ \t]*infobox(?:[ \t]+(.*))?", re.I)
_BOX_CLOSE = re.compile(r":::[ \t]*")


def _without_infoboxes(text: str, *, keep_words: bool = False) -> str:
    """The text without its infoboxes, or (keep_words) only without the marks around them."""
    lines = text.split("\n")
    closing = [i for i, line in enumerate(lines) if _BOX_CLOSE.fullmatch(line)]
    out, i = [], 0
    for end in closing:
        while i < end:
            opening = _BOX_OPEN.fullmatch(lines[i])
            if opening:
                out += ["", *([opening[1] or "", *lines[i + 1:end]] if keep_words else []), ""]
                i = end + 1
            else:
                out.append(lines[i])
                i += 1
    return "\n".join(out + lines[i:])


def _inline(text: str) -> str:
    text = _LINK.sub(r"\1", _IMAGE.sub("", text))
    text = _SCRIPT_TAG.sub("", _BREAK.sub(" ", text))
    text = _SCRIPT.sub(r"\2", _SCRIPT.sub(r"\2", text))  # twice: one may stand in the other
    return re.sub(r"\\([\\`*_{}\[\]()#+.!~^>|-])", r"\1", _EMPHASIS.sub("", text))


def plain_text(body: str) -> str:
    """The words of an article without its Markdown, for searching."""
    text = _LINE_START.sub("", _RULE.sub("", re.sub(r"^#{1,6}\s+", "", _without_infoboxes(body or "", keep_words=True), flags=re.M)))
    return " ".join(_inline(text).split())


def _cut(words: str, limit: int) -> str:
    return words if len(words) <= limit else words[:limit].rsplit(" ", 1)[0].rstrip(" ,;:–-") + "…"


def opening(body: str, limit: int = 700) -> list[str]:
    """The paragraphs the article begins with, as plain text: about ``limit`` characters of them, and
    nothing after the first heading, list, table or line that follows them. Glosses are left out."""
    text = _GLOSS.sub("", _without_infoboxes(_FENCE.sub("", (body or "").replace("\r\n", "\n"))))
    out, left = [], limit
    for block in re.split(r"\n\s*\n", text):
        # a heading may stand directly above its paragraph
        below = re.sub(r"\A(?:\s{0,3}#{1,6}[^\n]*(?:\n|\Z))+", "", block)
        other = re.match(r"\s*(#|\||[-*+]\s|\d+[.)]\s)", below) or _RULE.fullmatch(below.strip())
        if out and (other or below != block):
            break
        words = "" if other else " ".join(_inline(_LINE_START.sub("", below)).split())
        if not words:
            continue  # (a picture, say)
        out.append(_cut(words, left))
        left -= len(words)
        if left < 80:  # no room for more than a few words
            break
    return out


def excerpt(body: str, limit: int = 240) -> str:
    """The start of the article's first paragraph (not a heading, list, table, picture or infobox)."""
    return _cut(next(iter(opening(body, limit)), ""), limit)
