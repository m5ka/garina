"""Words in other languages named in etymologies, linked to Wiktionary when it has a page.

An etymology such as “calque latin professor; an- + swarā + -ān” names a language followed by a
word: *professor* links to https://en.wiktionary.org/wiki/professor#Latin. Many such words have
no Wiktionary entry, so a word only becomes a link once its page is known to exist, which is
recorded in WiktionaryPage. Pages are checked in batches through the MediaWiki API (50 titles a
request, with the language's “lemmas” / “non-lemma forms” categories to tell whether the page has
a section for that language): by `manage.py check_wiktionary`, and in the background when an
entry is saved or a language's Wiktionary name changes.

Cognates use the same pages and cache, so a cognate whose page does not exist can be shown so.
"""

import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import close_old_connections, transaction
from django.utils import timezone

from .borrowings import language_key
from .cognates import page_url, safe_url, wiktionary_name, wiktionary_page

log = logging.getLogger(__name__)

API = "https://en.wiktionary.org/w/api.php"
BATCH = 50  # titles per request (the API's limit for ordinary clients)
RECHECK_MISSING_AFTER = timedelta(days=30)  # pages get written: look again now and then

Page = tuple[str, str]  # (title, section)


# ---------------------------------------------------------------------------
# Finding the words
# ---------------------------------------------------------------------------

# Glosses in quotes are not searched for languages and end a word: latin scientia "knowledge".
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
# A word: up to a space or punctuation that separates parts of an etymology.
_WORD = re.compile(r"\*?[^\s;,+()\[\]{}\"“”<>=?/|~]+")
# A reconstruction may have optional parts: *bʰ(e)wh₂-, *low(h₃)tos (its page: bʰewh₂-, lowh₃tos).
_RECONSTRUCTION = re.compile(r"\*[^\s;,+\[\]{}\"“”<>=?/|~]+")


def _word_at(text: str, start: int) -> str:
    """The word starting at ``start`` (with a reconstruction's optional parts), or ''."""
    m = (_RECONSTRUCTION if text.startswith("*", start) else _WORD).match(text, start)
    if not m:
        return ""
    form = m.group().rstrip(_TRAILING)
    while form.endswith(")") and form.count(")") > form.count("("):  # “(*wis(s)léh₂)”
        form = form[:-1]
    return form


def _page_for(lang, form: str):
    return wiktionary_page(lang, re.sub(r"[()]", "", form))
_TRAILING = ".:!’'"
# between reconstructions of one language: “*a ← *b”, “*a or *b”, “*a / *b”, “*a ~ *b”
_CHAIN = re.compile(r"\s*(?:←|<|/|~|,|\bor\b)\s*(?=\*)")
# Words after a language name that are not forms: “latin and greek”, “french via …”.
_NOT_FORMS = {"and", "or", "cf", "via", "from", "of", "source", "origin", "word", "words", "form",
              "calque", "see", "influence", "name", "loan", "borrowing", "root", "with", "the", "a"}


def _fold(text: str) -> str:
    """Lower case without accents, one character for one, so match positions stay valid."""
    out = []
    for c in text:
        base = unicodedata.normalize("NFKD", c)
        base = "".join(b for b in base if not unicodedata.combining(b)).lower()
        out.append(base if len(base) == 1 else c.lower() if len(c.lower()) == 1 else c)
    return "".join(out)


@dataclass
class Mention:
    start: int  # the word's position in the etymology text
    end: int
    form: str
    language: object  # Language
    title: str
    section: str
    url: str

    @property
    def page(self) -> Page:
        return self.title, self.section


class Finder:
    """Finds language + word mentions, for every language that is not ignored."""

    def __init__(self, languages=None):
        if languages is None:
            from .models import Language

            languages = Language.objects.filter(ignored=False)
        self.by_key = {}
        for lang in languages:
            for name in [lang.name, *lang.aliases]:
                key = language_key(name)
                if key:
                    self.by_key.setdefault(key, lang)
        keys = sorted(self.by_key, key=len, reverse=True)  # “koine greek” before “koine”
        # “byz greek” also matches “Byz. Greek”; an abbreviation may end in a full stop (“lat.”)
        alternatives = [r"\.?\s+".join(map(re.escape, k.split(" "))) for k in keys]
        self.pattern = re.compile(
            r"(?<![\w*-])(" + "|".join(alternatives) + r")\.?(?=\s)", re.UNICODE
        ) if keys else None

    def find(self, text: str) -> list[Mention]:
        if not text or self.pattern is None:
            return []
        masked = _QUOTED.sub(lambda m: " " * len(m.group()), text)
        folded = _fold(masked)
        found = []
        for m in self.pattern.finditer(folded):
            lang = self.by_key.get(language_key(m.group(1)))
            rest = re.match(r"\s+", masked[m.end():])
            if not lang or not rest:
                continue
            start = m.end() + rest.end()
            form = _word_at(masked, start)
            if not form:
                continue
            # (subscripts ₁₂₃ in laryngeals are not numbers)
            if (not any(ch.isalpha() for ch in form) or re.search(r"[0-9]", form)
                    or form.lower() in _NOT_FORMS or language_key(form) in self.by_key):
                continue
            page = _page_for(lang, form)
            if page:
                found.append(Mention(start, start + len(form), form, lang, *page))
            # Reconstructions in a chain belong to the same language: “pie *h̥₁gʷnis ←
            # *h₁n̥gʷnís”, “pgmc *x or *y”, “pie *a / *b”.
            end = start + len(form)
            while form.startswith("*"):
                step = _CHAIN.match(masked, end)
                form = _word_at(masked, step.end()) if step else ""
                page = _page_for(lang, form) if form.startswith("*") and len(form) > 1 else None
                if not page:
                    break
                found.append(Mention(step.end(), step.end() + len(form), form, lang, *page))
                end = step.end() + len(form)
        return found


# ---------------------------------------------------------------------------
# The cache
# ---------------------------------------------------------------------------


def known(pages) -> dict[Page, str | None]:
    """For pages that were checked: the URL of the page found, or None if there is none.
    Unchecked pages are left out."""
    from .models import WiktionaryPage

    pages = set(pages)
    if not pages:
        return {}
    titles = {t for t, _ in pages}
    rows = WiktionaryPage.objects.filter(title__in=titles).values_list("title", "section", "exists", "found_title")
    return {(t, s): page_url(found or t, s) if e else None for t, s, e, found in rows if (t, s) in pages}


def to_check(pages, *, recheck_all: bool = False) -> list[Page]:
    """Pages never checked, plus pages found missing a while ago (they may have been written)."""
    from .models import WiktionaryPage

    pages = set(pages)
    if recheck_all:
        return sorted(pages)
    fresh = timezone.now() - RECHECK_MISSING_AFTER
    done = set()
    titles = {t for t, _ in pages}
    for t, s, exists, at in WiktionaryPage.objects.filter(title__in=titles).values_list(
            "title", "section", "exists", "checked_at"):
        if exists or at > fresh:
            done.add((t, s))
    return sorted(pages - done)


def entry_pages(entry, finder: Finder | None = None) -> list[Page]:
    """The pages an entry's etymology words and cognates (without a custom link) would link to."""
    finder = finder or Finder()
    pages = [m.page for m in finder.find(entry.etymology)]
    for c in entry.cognates.select_related("language"):
        if not safe_url(c.url):
            page = wiktionary_page(c.language, c.form)
            if page:
                pages.append(page[:2])
    return pages


# ---------------------------------------------------------------------------
# Asking Wiktionary
# ---------------------------------------------------------------------------


class Unavailable(Exception):
    """Wiktionary could not be asked (no network, rate limited, lagging)."""

    def __init__(self, message, retry_after: float = 0):
        super().__init__(message)
        self.retry_after = retry_after


def user_agent() -> str:
    contact = settings.GARINA_WIKTIONARY_CONTACT
    return "dictionary-link-checker/1.0" + (f" ({contact})" if contact else "")


def asked_titles(query: dict, titles: list[str]) -> dict[str, list[str]]:
    """{title in the answer: the asked titles it answers}. The API answers under the page's own
    title: after normalising one (reported URL-encoded when the Unicode changed) or following a
    redirect, and once for two asked titles that lead to one page (*h₂ógeh₂ redirects to *h₂ógr̥,
    and both may be asked)."""
    step = {}
    for n in query.get("normalized", []) + query.get("redirects", []):
        source = unquote(n["from"]) if n.get("fromencoded") else n["from"]
        step[unicodedata.normalize("NFC", source)] = n["to"]
    answers = {}
    for asked in titles:
        title, seen = unicodedata.normalize("NFC", asked), set()
        while title in step and title not in seen:
            seen.add(title)
            title = step[title]
        answers.setdefault(title, []).append(asked)
    return answers


def fetch(titles: list[str], section: str) -> dict[str, bool]:
    """Ask the API about up to 50 titles: does each page exist (with a section for ``section``)?"""
    params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5",
              "titles": "|".join(titles)}
    if section:
        # a page has a language's section when it is in that language's lemma or form categories
        params |= {"prop": "categories", "cllimit": "max",
                   "clcategories": f"Category:{section} lemmas|Category:{section} non-lemma forms"}
    request = Request(f"{API}?{urlencode(params)}", headers={"User-Agent": user_agent(),
                                                                "Accept-Encoding": "identity"})
    try:
        with urlopen(request, timeout=20) as response:
            retry = response.headers.get("Retry-After")
            data = json.load(response)
    except HTTPError as e:
        raise Unavailable(f"Wiktionary answered {e.code}", float(e.headers.get("Retry-After") or 5)) from e
    except (URLError, TimeoutError, ValueError) as e:
        raise Unavailable(f"Wiktionary could not be reached ({e})") from e
    if "error" in data:
        raise Unavailable(f"Wiktionary: {data['error'].get('info', 'error')}", float(retry or 5))
    query = data.get("query", {})
    answers = asked_titles(query, titles)
    result = {}
    for page in query.get("pages", []):
        for title in answers.get(page["title"], []):
            if page.get("missing") or page.get("invalid"):
                result[title] = False
            else:
                result[title] = bool(page.get("categories")) if section else True
    # titles the API did not mention (should not happen) count as missing
    return {t: result.get(t, False) for t in titles}


def _capitalised(title: str) -> str | None:
    """europa → Europa: names are often written in lower case in etymologies."""
    if title.startswith("Reconstruction:") or not title[:1].islower():
        return None
    return title[:1].upper() + title[1:]


def check(pages, *, pause: float = 0, on_batch=None) -> dict[Page, bool]:
    """Ask Wiktionary about pages and record the answers. A lower-case word that is not found is
    looked for capitalised too. Raises Unavailable if Wiktionary can't be asked (answers from
    batches before that are kept)."""
    from .models import WiktionaryPage

    by_section: dict[str, list[str]] = {}
    for title, section in sorted(set(pages)):
        by_section.setdefault(section, []).append(title)
    answers: dict[Page, bool] = {}
    requests = 0

    def ask(titles, section):
        nonlocal requests
        if requests and pause:
            time.sleep(pause)
        requests += 1
        return fetch(titles, section)

    for section, titles in by_section.items():
        for i in range(0, len(titles), BATCH):
            batch = titles[i:i + BATCH]
            found = ask(batch, section)
            alternatives = {t: _capitalised(t) for t in batch if not found[t] and _capitalised(t)}
            found_as = {}
            if alternatives:
                capital = ask(sorted(set(alternatives.values())), section)
                found_as = {t: alt for t, alt in alternatives.items() if capital.get(alt)}
            now = timezone.now()
            for title in batch:
                exists = found[title] or title in found_as
                WiktionaryPage.objects.update_or_create(
                    title=title, section=section,
                    defaults={"exists": exists, "found_title": found_as.get(title, ""), "checked_at": now})
                answers[(title, section)] = exists
            if on_batch:
                on_batch(section, batch, {t: answers[(t, section)] for t in batch})
    return answers


# Background checks: one queue and one worker thread per process, so saves never wait on
# Wiktionary, each page is asked about once however often it is queued, and Wiktionary gets a
# single, paced stream of requests rather than a thread per save.
MAX_QUEUED = 2000
MAX_PER_CALL = 200
_queue_lock = threading.Lock()
_queued: dict[Page, None] = {}  # an ordered set
_worker: threading.Thread | None = None


def _drain():
    global _worker
    try:
        while True:
            with _queue_lock:
                batch = list(_queued)[:BATCH]
                if not batch:
                    _worker = None
                    return
                for page in batch:
                    del _queued[page]
            try:
                check(batch, pause=1)
            except Unavailable as e:
                # try again on a later save; drop the rest of the queue for now
                log.info("Wiktionary check skipped: %s", e)
                with _queue_lock:
                    _queued.clear()
            except Exception:  # a background check must never break anything
                log.exception("Wiktionary check failed")
            finally:
                close_old_connections()
            time.sleep(1)
    finally:
        with _queue_lock:
            if _worker is threading.current_thread():
                _worker = None


def _enqueue(pages) -> None:
    global _worker
    with _queue_lock:
        for page in pages:
            if len(_queued) >= MAX_QUEUED:
                break
            _queued.setdefault(page)
        if _queued and _worker is None:
            _worker = threading.Thread(target=_drain, name="wiktionary-check", daemon=True)
            _worker.start()


def check_later(pages, *, limit: int = MAX_PER_CALL) -> None:
    """Queue unchecked pages for the background check once the current transaction commits."""
    if not settings.GARINA_WIKTIONARY_ONLINE:
        return
    pages = to_check(pages)[:limit]
    if pages:
        transaction.on_commit(lambda: _enqueue(pages))


# ---------------------------------------------------------------------------
# For the API
# ---------------------------------------------------------------------------


def _utf16(text: str, index: int) -> int:
    """A position as JavaScript counts it (UTF-16 code units)."""
    return len(text[:index].encode("utf-16-le")) // 2


def _utf16_positions(text: str):
    """A function giving JavaScript positions, for many positions in one text: counts each
    character once rather than re-encoding the text for every position."""
    if text.isascii():
        return lambda index: index
    offsets = [0]
    for ch in text:
        offsets.append(offsets[-1] + (2 if ord(ch) > 0xFFFF else 1))
    return offsets.__getitem__


def etymology_links(text: str, finder: Finder | None = None) -> list[dict]:
    """Words in an etymology that have a Wiktionary page, with JavaScript string positions."""
    mentions = (finder or Finder()).find(text)
    urls = known(m.page for m in mentions)
    js = _utf16_positions(text)
    return [
        {"start": js(m.start), "end": js(m.end), "form": m.form,
         "language": wiktionary_name(m.language), "url": urls[m.page]}
        for m in mentions if urls.get(m.page)
    ]


def preview(text: str, *, check_now: bool) -> list[dict]:
    """Every language + word in an etymology with its page's status, for the editor:
    linked (the page exists), missing, or unchecked. With ``check_now``, unchecked pages are
    queued for the background check; asking again a few seconds later shows the result."""
    mentions = Finder().find(text)
    pages = [m.page for m in mentions]
    if check_now and settings.GARINA_WIKTIONARY_ONLINE:
        # never in the request itself: a slow Wiktionary must not hold up a server worker
        _enqueue(to_check(pages)[:MAX_PER_CALL])
    urls = known(pages)
    return [
        {"form": m.form, "language": wiktionary_name(m.language), "url": urls.get(m.page) or m.url,
         "status": "unchecked" if m.page not in urls else "linked" if urls[m.page] else "missing"}
        for m in mentions
    ]
