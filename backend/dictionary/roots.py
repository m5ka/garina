"""Roots of inherited words (PIE *h₂wes-), and finding them on Wiktionary.

A word inherited from an ancestor language (an etymology like “pie *h₂wésus”) can be filed under
the root it comes from. Wiktionary's reconstruction pages say which root a word is formed from in
a structured way:

    {{etymon|ine-pro|id=water|:af|*wed-<id:water>|*-r̥<id:mass nouns>|pos=word}}   (*wódr̥)
    {{etymon|ine-pro|id=dwell|pos=root}}                                          (*h₂wes- itself)
    From {{suffix|ine-pro|*ǵenh₁-|*-tis|t1=to produce; ...}}.                      (older pages)

so `fill_from_wiktionary` reads the page of each inherited word's form and files the word under
the root named there (following one step when the page names another word instead of a root).
"""

import json
import logging
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.core.cache import cache
from django.db import close_old_connections, transaction
from django.utils import timezone

from . import wiktionary
from .cognates import wiktionary_page
from .text import root_key

log = logging.getLogger(__name__)


def _page(root):
    page = wiktionary_page(root.language, root.form if root.form.startswith("*") else f"*{root.form}")
    return page


def serialize_roots(roots, counts: dict | None = None) -> list[dict]:
    """Roots for the API, each with its Wiktionary link (unless the page is known not to exist)
    and its number of words. One query for the links, whatever the number of roots."""
    roots = list(roots)
    pages = {r.id: _page(r) for r in roots}
    status = wiktionary.known([p[:2] for p in pages.values() if p])
    out = []
    for r in roots:
        page = pages[r.id]
        url = (status[page[:2]] or "") if page and page[:2] in status else (page[2] if page else "")
        count = (counts or {}).get(r.id, getattr(r, "word_count", None))
        out.append({"id": r.id, "form": r.form, "meaning": r.meaning, "language": r.language.name,
                    "url": url, "count": count if count is not None else r.entry_links.count()})
    return out


def starred(form: str) -> str:
    form = form.strip()
    return form if form.startswith("*") else "*" + form


def meaning_key(meaning: str) -> str:
    """‘To bite’ → bite: what makes two meanings of a root the same."""
    m = re.sub(r"[‘’'\"“”]", "", (meaning or "").lower())
    m = re.sub(r"^to\s+", "", m.strip())
    return " ".join(m.split())


def root_clash(language, form: str, meaning: str = "", exclude=None) -> str | None:
    """Why a root with this form and meaning can't be added (or renamed to), or None.

    Several roots may share a form (*h₃ed- “to bite”, *h₃ed- “to smell”) if their meanings tell
    them apart; so a second one needs a meaning, and so does the first."""
    from .models import Root

    form = starred(form)
    same = Root.objects.filter(language=language, key=root_key(form))
    if exclude is not None:
        same = same.exclude(pk=exclude.pk)
    same = list(same)
    if not same:
        return None
    wanted = meaning_key(meaning)
    for r in same:
        if meaning_key(r.meaning) == wanted:
            if wanted:
                return f"{r.form} ‘{r.meaning}’ is already there."
            return (f"{r.form} is already there. If this is another root with the same form, "
                    "give it a meaning to tell the two apart.")
    if not wanted:
        return (f"{same[0].form} is already there. If this is another root with the same form, "
                "give it a meaning to tell them apart.")
    unlabelled = next((r for r in same if not r.meaning), None)
    if unlabelled:
        return (f"{unlabelled.form} is already there without a meaning: give it one first, "
                "so the two roots with this form can be told apart.")
    return None


def get_or_create_root(language, form: str, meaning: str = ""):
    """The root with this spelling (accents aside) and meaning, made if new (as from Wiktionary).

    With one root of that form, a meaning that fits it (or none) picks it, and fills in its
    meaning if it has none; a clearly different meaning makes a second root of the same form
    (*h₃ed- “bite” and “smell”). Returns (None, False) when it can't tell which one is meant."""
    from .models import Root

    form, meaning = starred(form), meaning.strip()[:200]
    same = list(Root.objects.filter(language=language, key=root_key(form)))
    wanted = meaning_key(meaning)
    if not same:
        return Root.objects.create(language=language, form=form, meaning=meaning), True
    exact = [r for r in same if meaning_key(r.meaning) == wanted]
    if exact:
        return exact[0], False
    if not wanted:
        return (same[0], False) if len(same) == 1 else (None, False)
    loose = [r for r in same if r.meaning and (wanted in meaning_key(r.meaning) or meaning_key(r.meaning) in wanted)]
    if len(loose) == 1:
        return loose[0], False
    unlabelled = [r for r in same if not r.meaning]
    if len(same) == 1 and unlabelled:
        root = unlabelled[0]
        root.meaning = meaning
        root.save(update_fields=["meaning"])
        return root, False
    if unlabelled or loose:
        return None, False  # can't tell which
    return Root.objects.create(language=language, form=form, meaning=meaning), True


# ---------------------------------------------------------------------------
# Reading Wiktionary
# ---------------------------------------------------------------------------

def fetch_wikitext(titles: list[str]) -> dict[str, str | None]:
    """Page text for up to 50 titles (None: no such page). Follows redirects."""
    params = {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5", "redirects": "1",
              "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": "|".join(titles)}
    request = Request(f"{wiktionary.API}?{urlencode(params)}",
                      headers={"User-Agent": wiktionary.user_agent(), "Accept-Encoding": "identity"})
    try:
        with urlopen(request, timeout=30) as response:
            data = json.load(response)
    except HTTPError as e:
        raise wiktionary.Unavailable(f"Wiktionary answered {e.code}", float(e.headers.get("Retry-After") or 5)) from e
    except (URLError, TimeoutError, ValueError) as e:
        raise wiktionary.Unavailable(f"Wiktionary could not be reached ({e})") from e
    if "error" in data:
        raise wiktionary.Unavailable(f"Wiktionary: {data['error'].get('info', 'error')}")
    query = data.get("query", {})
    renamed = {}
    for step in query.get("normalized", []) + query.get("redirects", []):
        renamed[step["to"]] = renamed.get(step["from"], step["from"])
    texts = {}
    for page in query.get("pages", []):
        title = renamed.get(page["title"], page["title"])
        if page.get("missing") or page.get("invalid") or not page.get("revisions"):
            texts[title] = None
        else:
            texts[title] = page["revisions"][0]["slots"]["main"]["content"]
    return {t: texts.get(t) for t in titles}


_TEMPLATE = re.compile(r"\{\{((?:[^{}]|\{\{[^{}]*\}\})*)\}\}")
_AFFIX_TEMPLATES = {"suffix", "suf", "affix", "af", "prefix", "pre", "compound", "com", "confix", "con"}


def _params(body: str) -> tuple[list[str], dict[str, str]]:
    positional, named = [], {}
    for part in body.split("|")[1:]:
        key, eq, value = part.partition("=")
        if eq and re.fullmatch(r"[\w ]+", key.strip()):
            named[key.strip()] = value.strip()
        else:
            positional.append(part.strip())
    return positional, named


def _is_root(form: str) -> bool:
    return form.startswith("*") and form.endswith("-") and not form.startswith("*-")


def parse_root(text: str, page_form: str):
    """→ ("root", form, meaning) | ("word", form, "") to follow | None, from a page's wikitext."""
    if not text:
        return None
    for m in _TEMPLATE.finditer(text):
        body = m.group(1)
        name = body.split("|", 1)[0].strip()
        positional, named = _params(body)
        if name == "etymon" and positional[:1] == ["ine-pro"]:
            if named.get("pos") == "root":
                return "root", page_form, named.get("id", "")
            if ":af" in positional:
                for part in positional[positional.index(":af") + 1:]:
                    if part.startswith(":"):
                        break
                    form = re.sub(r"<[^>]*>", "", part).strip()
                    meaning = (re.search(r"<id:([^>]*)>", part) or [None, ""])[1]
                    if _is_root(form):
                        return "root", form, meaning
                for part in positional[positional.index(":af") + 1:]:
                    form = re.sub(r"<[^>]*>", "", part).strip()
                    if form.startswith("*") and not form.startswith("*-") and not form.endswith("-"):
                        return "word", form, ""
        if name in _AFFIX_TEMPLATES and positional[:1] == ["ine-pro"]:
            for i, form in enumerate(positional[1:], start=1):
                if _is_root(form):
                    return "root", form, named.get(f"t{i}", named.get(f"gloss{i}", ""))
    if "{{ine-root" in text:
        return "root", page_form, ""
    return None


def _fetch_patiently(titles, attempts: int = 4):
    """fetch_wikitext, waiting and trying again when Wiktionary asks us to slow down."""
    for attempt in range(attempts):
        try:
            return fetch_wikitext(titles)
        except wiktionary.Unavailable as e:
            if attempt == attempts - 1:
                raise
            time.sleep(max(e.retry_after, 10 * (attempt + 1)))


def find_roots(forms, language, *, pause: float = 3.0, on_found=None) -> dict[str, tuple[str, str]]:
    """{form: (root form, meaning)} for the forms whose Wiktionary page names a root; each is
    passed to on_found(form, root, meaning) as soon as it is known. Also records which of the
    pages exist, so the forms become links in etymologies."""
    from .models import WiktionaryPage

    def titles_for(fs):
        out = {}
        for f in fs:
            page = wiktionary_page(language, re.sub(r"[()]", "", f if f.startswith("*") else f"*{f}"))
            if page:
                out[page[0]] = f
        return out

    found, follow = {}, {}
    pending = titles_for(sorted(set(forms)))
    first = True
    for round_ in range(2):  # the forms' own pages, then once more for words they come from
        titles = sorted(pending)
        for i in range(0, len(titles), wiktionary.BATCH):
            if not first:
                time.sleep(pause)
            first = False
            batch = titles[i:i + wiktionary.BATCH]
            texts = _fetch_patiently(batch)
            now = timezone.now()
            for title in batch:
                WiktionaryPage.objects.update_or_create(
                    title=title, section="", defaults={"exists": texts[title] is not None, "found_title": "", "checked_at": now})
                form = pending[title]
                result = parse_root(texts[title], "*" + title.split("/", 1)[1])
                if result and result[0] == "root":
                    for original in [form, *follow.get(form, [])]:
                        if original not in found:
                            found[original] = (result[1], result[2])
                            if on_found:
                                on_found(original, result[1], result[2])
                elif result and round_ == 0:
                    follow.setdefault(result[1], []).append(form)
        pending = {t: f for t, f in titles_for(follow).items() if f not in found}
        if not pending:
            break
    return found


# ---------------------------------------------------------------------------
# Filling in roots for inherited words
# ---------------------------------------------------------------------------

def inherited_without_root():
    """Entries inherited from an ancestor language that have no root yet."""
    from .models import Borrowing, Entry

    inherited = Borrowing.objects.filter(kind=Borrowing.Kind.INHERITED).values("entry_id")
    return Entry.objects.filter(pk__in=inherited, root_links__isnull=True)


def fill_from_wiktionary(*, dry_run: bool = False, on_progress=None) -> dict:
    """File inherited words without a root under the root Wiktionary gives for their form."""
    from .models import Borrowing, EntryRoot, Language

    stats = {"entries": 0, "forms": 0, "with_root": 0, "new_roots": 0}
    for language in Language.objects.filter(ancestor=True):
        finder = wiktionary.Finder([language])
        ids = Borrowing.objects.filter(kind=Borrowing.Kind.INHERITED, language=language).values("entry_id")
        first_form = {}
        for entry in inherited_without_root().filter(pk__in=ids).only("pk", "etymology"):
            mentions = [m for m in finder.find(entry.etymology) if m.form.startswith("*")]
            if mentions:
                first_form[entry.pk] = mentions[0].form
        stats["entries"] += len(first_form)
        stats["forms"] += len(set(first_form.values()))
        by_form = {}
        for entry_id, form in first_form.items():
            by_form.setdefault(form, []).append(entry_id)

        def save(form, root_form, meaning):
            stats["with_root"] += len(by_form.get(form, []))
            if on_progress:
                on_progress(stats["with_root"])
            if dry_run:
                return
            with transaction.atomic():
                root, made = get_or_create_root(language, root_form, meaning)
                if root is None:
                    return
                stats["new_roots"] += made
                for entry_id in by_form.get(form, []):
                    EntryRoot.objects.get_or_create(entry_id=entry_id, root=root,
                                                    defaults={"source": EntryRoot.Source.WIKTIONARY})

        roots = find_roots(list(by_form), language, on_found=save)
        if dry_run:
            stats["root_forms"] = sorted({r for r, _ in roots.values()})
    return stats


# One run at a time, across all server processes (the cache is shared).
_LOCK = "roots-fill-running"
_STATUS = "roots-fill-status"


def fill_status() -> dict:
    return cache.get(_STATUS) or {"state": "idle"}


def start_fill() -> bool:
    """Start filling roots in the background. False if a run is already going."""
    if not cache.add(_LOCK, True, timeout=3 * 3600):
        return False
    cache.set(_STATUS, {"state": "running", "started": timezone.now().isoformat(), "found": 0}, None)

    def run():
        try:
            stats = fill_from_wiktionary(
                on_progress=lambda n: cache.set(_STATUS, {**fill_status(), "found": n}, None))
            cache.set(_STATUS, {"state": "done", "finished": timezone.now().isoformat(), **stats}, None)
        except wiktionary.Unavailable as e:
            cache.set(_STATUS, {"state": "failed", "error": str(e)}, None)
        except Exception as e:  # never break the server
            log.exception("Filling roots failed")
            cache.set(_STATUS, {"state": "failed", "error": str(e)}, None)
        finally:
            cache.delete(_LOCK)
            close_old_connections()

    threading.Thread(target=run, name="roots-fill", daemon=True).start()
    return True
