"""Link previews: what Discord, WhatsApp, Slack, iMessage, Mastodon and the like show for a link
to the site.

Those apps read a page's <meta> tags (Open Graph, Twitter cards) without running its scripts, so
the web server puts them into the page. For a word ``head_tags`` writes them (title, a description with the meanings, period and origin, the period's colour, which Discord uses for
its embed, and a preview card). ``card`` draws that card: the headword, its spelling in the
Etruscan alphabet, grammar, meanings and period, beside the word's first picture if it has one.

The other pages (articles, works, varieties …) are looked up in previews.py. ``preview_tags`` writes
their tags, with the page's first picture or, without one, the card ``text_card`` draws.
"""

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from django.core.cache import cache

from . import pictures

NAME = "Wadgarinas Urdabāgs"
SITE_NAME = f"{NAME} · Oderian dictionary"
SITE_DESCRIPTION = "The Oderian language: its dictionary from Classical to Neo-Oderian, its grammar, works and encyclopedia."
PERIOD_COLOURS = {"classical": "#8a3ffc", "biblical": "#b28600", "medieval": "#198038", "neo": "#0f62fe"}
DEFAULT_COLOUR = "#0f62fe"
FONTS = Path(__file__).resolve().parent / "fonts"
WIDTH, HEIGHT = 1200, 630

_SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
_MARKDOWN = re.compile(r"(\*\*|__|\*|_|`)")


def plain(text: str) -> str:
    return " ".join(_EMOJI.sub("", _MARKDOWN.sub("", text or "")).split())


def headword(data: dict) -> str:
    return data["headword"] + (str(data["homonym"]).translate(_SUPERSCRIPTS) if data.get("homonym") else "")


def _years(year) -> str:
    if year is None:
        return "today"
    return f"{-year} BC" if year < 0 else f"{year} AD"


def _period(data: dict, periods: dict) -> dict | None:
    return periods.get(data.get("first_period"))


def grammar(pos: dict) -> str:
    stem = pos.get("stem") or ""
    parts = [pos.get("pos") or "word", pos.get("gender"), pos.get("transitivity"),
             "consonant stem" if stem == "cons stem" else stem]  # as the word page writes it
    return " · ".join(p for p in parts if p)


def meanings(pos: dict, limit: int = 6) -> list[str]:
    return [plain(g["text"]) for g in pos["glosses"][:limit]]


def origin(data: dict) -> str:
    kinds = {"inherited": "inherited from", "calque": "calque of", "borrowing": "borrowed from"}
    if data.get("borrowings"):
        b = data["borrowings"][0]
        form = re.search(r"\*[^\s;,+()]+", data.get("etymology") or "") if b["kind"] == "inherited" else None
        return f"{kinds.get(b['kind'], 'from')} {b['language']}" + (f" {form[0]}" if form else "")
    # not Markdown: its asterisks mark reconstructions (*h₂ébōl)
    text = " ".join(_EMOJI.sub("", (data.get("etymology") or "").split("\n")[0]).split())
    return f"from {text}" if text and len(text) <= 80 else ""


def description(data: dict, periods: dict) -> str:
    out = []
    for pos in data["parts_of_speech"]:
        listed = meanings(pos)
        senses = listed[0] if len(listed) == 1 else "; ".join(f"{i}. {m}" for i, m in enumerate(listed, 1))
        out.append(f"{senses} ({grammar(pos).replace(' · ', ', ')})")
    period = _period(data, periods)
    if period:
        out.append(f"{period['name']} word, first attested {_years(period['start_year'])}–{_years(period['end_year'])}")
    if source := origin(data):
        out.append(source)
    text = " · ".join(out)
    return text if len(text) <= 300 else text[:297].rstrip(" ;·,") + "…"


def periods_by_slug() -> dict:
    from .models import Period

    return {p["slug"]: p for p in Period.objects.values("slug", "name", "start_year", "end_year", "order")}


def card_version(entry, data: dict) -> str:
    first = next((p for pos in data["parts_of_speech"] for g in pos["glosses"] for p in g.get("pictures", [])), None)
    return f"{int(entry.updated_at.timestamp())}{'-' + first['url'].rsplit('/', 1)[-1][:8] if first else ''}"


def head_tags(*, base: str, entry=None, data: dict | None = None) -> str:
    """The <title> and <meta> tags for a page: a word's, or the site's."""
    if entry is None:
        title, desc, url, colour = SITE_NAME, SITE_DESCRIPTION, f"{base}/", DEFAULT_COLOUR
        image, alt = f"{base}/api/share/card", SITE_NAME
        page_title = "Oderian dictionary"
    else:
        periods = periods_by_slug()
        period = _period(data, periods)
        title, desc = headword(data), description(data, periods)
        url = f"{base}/entry/{entry.id}"
        colour = PERIOD_COLOURS.get(period["slug"] if period else "", DEFAULT_COLOUR) if period else DEFAULT_COLOUR
        image = f"{base}/api/share/entry/{entry.id}/card?v={card_version(entry, data)}"
        alt = f"{title}: {desc}"[:400]
        page_title = f"{title} · Oderian dictionary"
    return _tags(page_title=page_title, title=title, desc=desc, url=url, colour=colour, image=image, alt=alt)


# How the web server knows that there is nothing at an address: it answers 404 when the tags start
# with this (SHARE_TEMPLATE in frontend/vite.config.js).
MISSING = '<meta name="robots" content="noindex" />'


def missing_tags(*, base: str) -> str:
    """The site's own tags, for a page about something that does not exist."""
    return f"{MISSING}\n    {head_tags(base=base)}"


@dataclass
class Preview:
    """What a page that is not about a word shows in its preview (see previews.py)."""

    path: str
    title: str
    section: str = ""  # the part of the site it is in
    label: str = ""  # what it is, above the title on its card
    facts: str = ""  # a line about it, before the text
    text: str = ""  # its first paragraph, or what is in it
    fallback: str = SITE_DESCRIPTION  # said if there are neither facts nor text
    picture: object = None  # a dictionary.Picture
    kind: str = "website"
    page_title: str = ""  # in the browser's tab, if not “title · section”
    card_path: str = ""  # “work/a-christmas-carol”

    @property
    def description(self) -> str:
        lines = [line for line in (plain(self.facts), _shorten(plain(self.text), 300)) if line]
        return "\n".join(lines) or self.fallback

    @property
    def card_version(self) -> str:
        drawn = "\n".join([CARD_DESIGN, self.section, self.label, self.title, self.description])
        return hashlib.sha256(drawn.encode()).hexdigest()[:12]


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:·") + "…"


def preview_tags(preview: Preview, *, base: str) -> str:
    """The <title> and <meta> tags for a page that is not about a word."""
    title, picture = plain(preview.title) or preview.title, preview.picture
    if picture:
        image, size = f"{base}{pictures.url_for(picture.name)}", (picture.width, picture.height)
        alt = plain(picture.description) or picture.title or title
    else:
        image, size = f"{base}/api/share/card/{preview.card_path}?v={preview.card_version}", (WIDTH, HEIGHT)
        alt = f"{title}: {' '.join(preview.description.split())}"[:400]
    # as the app titles the page (frontend/src/lib/title.js)
    page_title = " · ".join(p for p in (preview.page_title or title, "" if preview.page_title else preview.section, "Oderian dictionary") if p)
    return _tags(page_title=page_title, title=title, desc=preview.description, url=f"{base}{preview.path}",
                 colour=DEFAULT_COLOUR, image=image, alt=alt, size=size, kind=preview.kind,
                 site_name=f"{NAME} · {preview.section}" if preview.section else SITE_NAME)


def _tags(*, page_title, title, desc, url, colour, image, alt, size=(WIDTH, HEIGHT), kind="website",
          site_name=SITE_NAME) -> str:
    e = html.escape
    tags = [
        f"<title>{e(page_title)}</title>",
        f'<meta name="description" content="{e(desc)}" />',
        f'<meta name="theme-color" content="{colour}" />',
        f'<link rel="canonical" href="{e(url)}" />',
        f'<meta property="og:type" content="{kind}" />',
        f'<meta property="og:site_name" content="{e(site_name)}" />',
        f'<meta property="og:title" content="{e(title)}" />',
        f'<meta property="og:description" content="{e(desc)}" />',
        f'<meta property="og:url" content="{e(url)}" />',
        f'<meta property="og:image" content="{e(image)}" />',
        f'<meta property="og:image:width" content="{size[0]}" />',
        f'<meta property="og:image:height" content="{size[1]}" />',
        f'<meta property="og:image:alt" content="{e(alt)}" />',
        '<meta name="twitter:card" content="summary_large_image" />',
        f'<meta name="twitter:title" content="{e(title)}" />',
        f'<meta name="twitter:description" content="{e(desc)}" />',
        f'<meta name="twitter:image" content="{e(image)}" />',
        f'<meta name="twitter:image:alt" content="{e(alt)}" />',
    ]
    return "\n    ".join(tags)


# ---------------------------------------------------------------------------
# The card
# ---------------------------------------------------------------------------

LETTERS = dict(zip("abcdefghijklmnopqrstuvwxz", "𐌀𐌁𐌂𐌃𐌄𐌘𐌗𐌇𐌉𐌉𐌊𐌋𐌌𐌍𐌏𐌐𐌒𐌓𐌔𐌕𐌖𐌅𐌖𐌗𐌆"))


def rasnas(word: str) -> str:
    """The word in the Etruscan alphabet, as on the site (src/lib/rasnas.js): ā → 𐌀:."""
    out = []
    for ch in unicodedata.normalize("NFD", word or "").lower():
        if ch == "̄":
            out.append(":")
        elif ch in LETTERS:
            out.append(LETTERS[ch])
        elif not unicodedata.combining(ch):
            out.append(ch)
    return "".join(out)


def _font(name: str, size: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(FONTS / f"{name}.ttf"), size)


def _fit(text: str, name: str, size: int, width: int, smallest: int):
    while size > smallest:
        font = _font(name, size)
        if font.getlength(text) <= width:
            return font
        size -= 4
    return _font(name, smallest)


def _wrap(text: str, font, width: int, lines: int) -> list[str]:
    words, out, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if font.getlength(trial) <= width:
            line = trial
            continue
        if line:
            out.append(line)
        line = word
        if len(out) == lines:
            break
    if line and len(out) < lines:
        out.append(line)
    if len(out) == lines and " ".join(out) != " ".join(words):
        last = out[-1]
        while last and font.getlength(last + "…") > width:
            last = last[:-1]
        out[-1] = last.rstrip(" ,;") + "…"
    return out


def _script(draw, xy, text: str, size: int, fill) -> None:
    """Etruscan letters in the Old Italic font; spaces and length colons in Plex (it has none)."""
    x, y = xy
    for ch in text:
        font = _font("oldit", size) if 0x10300 <= ord(ch) <= 0x1032F else _font("sans-400", size)
        draw.text((x, y), ch, font=font, fill=fill)
        x += font.getlength(ch)


def _hex(colour: str) -> tuple[int, int, int]:
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def card(data: dict | None) -> tuple[bytes, str]:
    """(image bytes, content type) of the preview card for a word (or the site, without one)."""
    from PIL import Image, ImageDraw, ImageOps

    image = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    ink, muted, faint = (22, 22, 22), (82, 82, 82), (198, 198, 198)
    left, top = 72, 96

    if data is None:  # the site's own card
        for i, colour in enumerate(PERIOD_COLOURS.values()):
            draw.rectangle([i * WIDTH // 4, 0, (i + 1) * WIDTH // 4, 14], fill=_hex(colour))
        _script(draw, (left, 150), rasnas("wadgarinas urdabāgs"), 44, muted)
        draw.text((left, 210), "Wadgarinas Urdabāgs", font=_fit("Wadgarinas Urdabāgs", "serif-600", 104, WIDTH - 2 * left, 60), fill=ink)
        draw.text((left, 350), "Oderian dictionary", font=_font("serif-400i", 48), fill=muted)
        for i, line in enumerate(_wrap(SITE_DESCRIPTION, _font("sans-400", 34), WIDTH - 2 * left, 2)):
            draw.text((left, 440 + i * 46), line, font=_font("sans-400", 34), fill=muted)
        out = BytesIO()
        image.save(out, "PNG", optimize=True)
        return out.getvalue(), "image/png"

    periods = periods_by_slug()
    ordered = sorted(periods.values(), key=lambda p: p["order"])
    first = _period(data, periods)
    last = periods.get(data.get("last_period")) if data.get("last_period") else None
    picture = next((p for pos in data["parts_of_speech"] for g in pos["glosses"] for p in g.get("pictures", [])), None)

    text_right = WIDTH - 72
    if picture:  # the picture on the right, cropped to fill a third of the card
        panel = 440
        try:
            name = picture["url"].rsplit("/", 1)[-1].removesuffix(".webp")
            with Image.open(pictures.path_for(name)) as photo:
                fitted = ImageOps.fit(photo.convert("RGB"), (panel, HEIGHT - 14), method=Image.LANCZOS)
            image.paste(fitted, (WIDTH - panel, 14))
            text_right = WIDTH - panel - 56
        except OSError:
            pass

    # the periods it is in use, as on the word page
    segment = WIDTH / max(1, len(ordered))
    for i, p in enumerate(ordered):
        in_use = first and p["order"] >= first["order"] and (last is None or p["order"] <= last["order"])
        draw.rectangle([round(i * segment), 0, round((i + 1) * segment), 14],
                       fill=_hex(PERIOD_COLOURS.get(p["slug"], DEFAULT_COLOUR)) if in_use else (224, 224, 224))

    width = text_right - left
    word = headword(data)
    script = rasnas(data["headword"])
    y = top - 20
    _script(draw, (left, y), script, 40, muted)
    y += 62
    head = _fit(word, "serif-600", 128, width, 56)
    draw.text((left, y), word, font=head, fill=ink)
    y += head.size + 36

    small = _font("serif-400i", 34)
    body = _font("sans-400", 36)
    num = _font("sans-600", 26)
    room = 470  # where the period line starts
    for pos in data["parts_of_speech"][:2]:
        if y > room - 60:
            break
        draw.text((left, y), grammar(pos), font=small, fill=muted)
        y += 52
        for i, meaning in enumerate(meanings(pos, 4), 1):
            lines = _wrap(meaning, body, width - 44, 2)
            if y + 46 * len(lines) > room:
                lines = lines[:1]
                if y + 46 > room:
                    break
            draw.text((left, y + 8), str(i), font=num, fill=faint)
            for line in lines:
                draw.text((left + 44, y), line, font=body, fill=ink)
                y += 46
            y += 6
        y += 14

    if first:
        colour = _hex(PERIOD_COLOURS.get(first["slug"], DEFAULT_COLOUR))
        line = f"{first['name']} word · first attested {_years(first['start_year'])}–{_years(first['end_year'])}"
        draw.text((left, 500), line, font=_fit(line, "sans-600", 28, width, 20), fill=colour)
    draw.text((left, 556), SITE_NAME, font=_fit(SITE_NAME, "sans-400", 26, width, 18), fill=muted)

    out = BytesIO()
    if picture:
        image.save(out, "JPEG", quality=90, optimize=True)
        return out.getvalue(), "image/jpeg"
    image.save(out, "PNG", optimize=True)
    return out.getvalue(), "image/png"


def cached_card(entry, data: dict) -> tuple[bytes, str]:
    key = f"share-card:{entry.id}:{card_version(entry, data)}"
    hit = cache.get(key)
    if hit is None:
        hit = card(data)
        cache.set(key, hit, 60 * 60 * 24 * 30)
    return hit


CARD_DESIGN = "1"  # change it when text_card draws differently, so that cards are drawn anew


@lru_cache(maxsize=4096)
def _drawable(ch: str) -> bool:
    """Whether the card fonts, which are cut down to the Latin letters, have a character."""
    font = _font("sans-400", 40)
    return ch.isspace() or bytes(font.getmask(ch)) != bytes(font.getmask("\uffff"))


def _latin(text: str) -> str:
    """The text without words in other scripts, which would be drawn as boxes; brackets with such a
    word in them go as a whole: “bagas (богъ)” → “bagas”."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\s*\([^()]{0,300}\)", lambda m: m[0] if all(map(_drawable, m[0])) else "", text)
    return " ".join(w for w in text.split() if all(map(_drawable, w)))


def text_card(preview: Preview) -> bytes:
    """The card (a PNG) of a page without a picture: what it is, its title, facts and first words."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    ink, muted = (22, 22, 22), (82, 82, 82)
    left, y, width = 72, 76, WIDTH - 2 * 72
    for i, colour in enumerate(PERIOD_COLOURS.values()):
        draw.rectangle([i * WIDTH // 4, 0, (i + 1) * WIDTH // 4, 14], fill=_hex(colour))

    if label := _latin(plain(preview.label)):
        font = _font("sans-600", 28)
        draw.text((left, y), _wrap(label, font, width, 1)[0], font=font, fill=_hex(DEFAULT_COLOUR))
        y += 48

    title = _latin(plain(preview.title)) or preview.section or NAME
    font = _fit(title, "serif-600", 104, width, 68)
    for line in _wrap(title, font, width, 2):  # a long one: smaller, on two lines
        draw.text((left, y), line, font=font, fill=ink)
        y += round(font.size * 1.2)
    y += 20

    bottom = 530  # above the site's name
    for text, name, size, step, colour in ((preview.facts, "serif-400i", 34, 44, muted),
                                           (preview.text or ("" if preview.facts else preview.fallback), "sans-400", 34, 46, ink)):
        font, room = _font(name, size), min(4, (bottom - y) // step)
        for line in _wrap(_latin(plain(text)), font, width, room) if room > 0 else []:
            draw.text((left, y), line, font=font, fill=colour)
            y += step
        y += 14
    draw.text((left, 556), SITE_NAME, font=_font("sans-400", 26), fill=muted)

    out = BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


def cached_text_card(preview: Preview) -> bytes:
    key = f"share-text-card:{preview.card_version}"
    hit = cache.get(key)
    if hit is None:
        hit = text_card(preview)
        cache.set(key, hit, 60 * 60 * 24 * 30)
    return hit
