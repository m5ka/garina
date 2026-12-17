# Security and robustness audit — 17 December 2026

> **Status (17 December 2026): phase 0 is done.** H1, H2, H3, H4, M1, M2, M3, M4, M5, M6, M7 (backup
> command, pre-migration and pre-import backups, the import guard; the nightly task, off-host copy
> and restore drill are set up in Coolify per README.md), M8 and L6 are fixed, and M9 in part (one
> de-duplicating queue per process). Phases 1 and 2 are still open.

Pre-deployment audit of the Oderian dictionary (garina) before it goes public on Coolify.

## How the audit was run

There were five parallel audits, each in its own area:

1. Sign-in, permissions and sessions.
2. Injection, XSS and untrusted input.
3. Deployment, configuration and the supply chain.
4. Robustness under load and abuse.
5. The logic of the code and data integrity.

Each audit read the code, then tested its findings against copies of the database:

- **Servers used:** a production-mode server (`GARINA_DEBUG=0`, gunicorn as in the Dockerfile, 2FA on where relevant), and the production Docker images built and run under a separate project name.
- **Browser tests:** Firefox, driven by Playwright.
- **What was not touched:** the real databases, the project files and the dev Docker stack.
- **External traffic:** none, apart from `npm audit` and `pip-audit` querying their vulnerability databases. Wiktionary outages were simulated with a proxy address that drops all traffic.

Labels used below:

- **verified:** reproduced against a running server or in a browser.
- **from code:** found by reading the code, not reproduced.

Findings that more than one audit reported are merged. The original IDs (AUTH-, INJ-, DEP-, ROB-, LOG-) are kept in brackets so they can be traced back.

## Summary

The core security model holds up well. There is **no critical finding**, and **no way was found to run script in a visitor's browser or to read or change data without editor rights**. The main risks for a public launch are these:

- **Availability.** Anyone on the internet can stall the site cheaply. An editor's normal typing in the etymology field can also stall it while Wiktionary is slow. Editor-sized input has no limits, so one bad save can make pages slow for everyone.
- **The Django admin login.** It is public and has no attempt limit. It also confirms when a password is correct.
- **Visibility and recovery.** Production logs no errors at all. Backups are not set up. Two editors saving the same entry silently overwrite each other, and revisions can't be restored.

| Severity | Count | Items |
|---|---|---|
| Critical | 0 | |
| High | 4 | H1 admin login, H2 slow-request stall, H3 Wiktionary preview stall, H4 lost updates |
| Medium | 11 | M1–M11 |
| Low | 13 | L1–L13 |
| Info | 8 | I1–I8 |

### Fix before going public (phase 0)

These are small, low-risk changes, about a day's work in total. Do them first:

1. Close the public Django admin, or limit its login attempts (H1).
2. Turn off `/api/docs` and `/api/openapi.json` in production (M3).
3. Caddy body buffering, body size limit and timeouts, plus threaded gunicorn workers (H2).
4. Move the Wiktionary check out of the preview request (H3).
5. Size limits on every input field, and range limits on integer parameters (M1, L6).
6. A linear-time form expansion (M2).
7. Strict sanitising for Markdown notes, and a Content-Security-Policy (M4, M5).
8. Error logging (M6).
9. Backups: nightly, off the host, a snapshot before each migration, and one restore drill (M7).
10. Fix the login throttle bugs (M8).
11. Optimistic locking on entry saves (H4). This is somewhat larger but important for editors.

Phases 1 and 2 (after launch) are listed at the end.

---

## High

### H1. The Django admin login is public, unthrottled, and confirms correct passwords [AUTH-1, DEP-1, LOG-13]
**Where:**
- `backend/config/urls.py` mounts `OTPAdminSite` at `/admin`.
- `frontend/Caddyfile` proxies `/admin` publicly.
- The login throttle (`accounts/security.py`) applies only to `/api/auth/*`.

**Verified:**
- 30 wrong passwords in a row for a staff account at `/admin/login/` all returned 200. None returned 429.
- A correct password without a one-time code gives a different message ("Please enter your OTP token."). So each guess tells the attacker whether the password was right.
- Admin login failures don't count towards the API's limit.

2FA still prevents a full takeover. But a confirmed password can be tried on other sites, and each guess ties up a worker for about 210 ms.

**Other admin problems:**
- **Edits skip the app's safeguards:** no revision is written and the search fields aren't refreshed. `Gloss.parent` is a raw id field, so a gloss can be given another entry's gloss as its parent.
- **Revisions can be deleted.**
- **Superusers can read every user's TOTP secret.**

**Fix (pick one):**
- **Recommended:** don't serve the admin in production. In `config/urls.py`, mount `admin/` only when `DEBUG` or a new `GARINA_ENABLE_ADMIN=1` is set. Keep `/static/` for WhiteNoise.
- **Or** restrict it in Caddy. `client_ip` is reliable here; see I1.
  ```
  @admin_denied {
      path /admin /admin/*
      not client_ip <your-ip>/32
  }
  respond @admin_denied 404
  ```
- **Or** keep it public but protected: override `OTPAdminSite.login` to call `check_throttle` and `record_failure`, and show one generic error message whatever went wrong.

**If the admin stays available:** make the dictionary models read-only there (`has_change_permission` returns False, or remove the registrations), and turn off deleting revisions.

### H2. Three slow anonymous requests take the whole site down [ROB-1, DEP-17, ROB-10]
**Where:**
- `backend/Dockerfile:43` runs gunicorn with 3 *sync* workers and a 30 s timeout.
- `frontend/Caddyfile` doesn't buffer request bodies and sets no timeouts.

**Verified:** each POST claimed a 100 KB body and then sent 1 byte per second. Each one held a worker until gunicorn's 30 s timeout. With three of them, `/api/health` didn't answer for 32 s, and the attacker simply reconnects. This was tested directly against gunicorn. The Caddy part comes from reading its config: Caddy streams bodies by default, so the attack should pass through. Traefik's default 60 s read timeout doesn't help either.

**Fix: do both of these.**
1. Caddyfile:
   ```
   {
       servers {
           timeouts {
               read_header 10s
               read_body   15s
               write       60s
               idle        2m
           }
       }
   }
   :80 {
       request_body /api/* {
           max_size 1MB
       }
       handle @backend {
           reverse_proxy {$GARINA_BACKEND:backend:8000} {
               request_buffers 1MB
               header_up X-Real-IP {client_ip}
           }
       }
       …
   }
   ```
2. Gunicorn, so that one slow client no longer blocks a whole process:
   ```
   gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 3 --worker-class gthread --threads 8
            --timeout 30 --graceful-timeout 20 --keep-alive 5
            --max-requests 2000 --max-requests-jitter 200 --no-control-socket
            --access-logfile - --forwarded-allow-ips "*"
   ```
   `--no-control-socket` also silences the `Permission denied: '/app/.gunicorn'` startup error (DEP-9). SQLite in WAL mode handles threads fine.

### H3. An editor typing in the etymology field can stall the public site while Wiktionary is slow [ROB-2]
**Where:**
- `dictionary/wiktionary.py:313-324`: `preview()` calls `check()` synchronously, with a 20 s timeout per request and no overall time limit.
- `views/EntryEditor.vue`: the preview is requested 700 ms after each pause in typing. Earlier requests are never cancelled.

**Verified (Wiktionary made unreachable):** each preview call took 20.1 s. Three typing pauses tied up all 3 workers. An anonymous search sent meanwhile waited 18.5 s.

**Simulated:** even with Wiktionary working normally, an etymology naming 18 languages needs 35 requests in a row inside one HTTP request. That can exceed the 30 s worker timeout.

**Fix:**
- `preview()` returns only what is already known (`known()`). Unchecked words go to the background checker (see M9) and show as "not checked yet".
- Frontend: cancel the previous preview request with an `AbortController`, and raise the debounce to about 1.2 s.

### H4. Concurrent edits are silently lost [LOG-1, LOG-10, ROB-11]
**Where:**
- `api.py:456-461` and `services.save_entry`.
- `EntryIn` has no version field.
- A PUT replaces the entry's whole tree.

**Verified:**
- Two PUTs based on the same version both succeeded. A gloss that editor A had added disappeared without warning.
- Synonyms are symmetric, so a stale synonym list also silently removes links from *other* entries.
- An update that races a delete brings the deleted entry back: `save()` updates 0 rows, then Django inserts it again (LOG-10).
- A save that is killed by the timeout after committing returns 500 although the data was saved. Retrying then creates a duplicate entry (ROB-11).

**Fix:**
- Add `base_updated_at: datetime | None` to `EntryIn`.
- In `save_entry`, inside `transaction.atomic()`, re-read the entry with `select_for_update()`. SQLite ignores the lock, but the transaction is IMMEDIATE, so this still works. Return 404 if the entry is gone, and 409 if `updated_at` has changed.
- Save with `force_update=True`.
- Frontend:
  - `toForm` keeps `updated_at`, and `toPayload` sends it.
  - On 409, show "This entry was changed by someone else since you opened it". Offer to reload, and keep the unsaved form so nothing is lost.

**Tests to add:**
- `test_stale_update_is_rejected`, including the synonym case.
- `test_update_after_delete_is_404`.

---

## Medium

### M1. No size limits on entry input [INJ-3, INJ-5, ROB-3, ROB-5, ROB-9]
**Where:**
- `dictionary/schemas.py:260-301`: etymology, notes, review note, forms, gloss text/note/origin/emoji/labels, examples, inflection notes, and every list are unbounded. Only the headword, cognates and see-also links have limits.
- SQLite doesn't enforce the models' `max_length`.
- The only cap is Django's 2.5 MB request body limit.

**Verified effects of a single editor save:**
- **A 2 MB etymology:** saving took 25 s. Every *anonymous* view of that entry then took 9.5 s, returned 4 MB and used 300 MB of worker memory. The cause is the quadratic `_utf16()` in `wiktionary.py:297-310`, run by `serialize_entry` on every view.
- **The write lock:** while a big save ran, logins and small saves waited 5–6 s. With three big saves at once, one failed with "database is locked" after 20 s and two workers were killed. Afterwards, renaming a language took over 30 s and was killed; on clean data it takes 65 ms.
- **Long link lists:** one save with `synonym_ids=range(50000)` made **every** entry page about 25× slower (9.8 → 257 ms). Throughput dropped from 175 to 23 requests/s. The cause is that the detail view prefetches the links *of each linked entry* too.
- **New languages:** 5000 cognates in new languages created 5000 global languages, which every visitor downloads in `/api/meta`.
- **Labels:** a 100,000-character label became public in `/api/meta`.
- **Revisions:** about 100 big saves grew the database from 4.7 to 50 MB in revision snapshots.

**Fix:**
1. Add `Field(max_length=…)` to every text field and list in the schemas, and reject larger input with 422. Suggested values, well above the largest real data (the longest etymology today is 173 characters, and the most glosses on one entry is 5):

   | Field | Limit |
   |---|---|
   | etymology | 5000 |
   | notes | 20000 |
   | review_note | 2000 |
   | gloss text | 1000 |
   | gloss note / origin | 4000 |
   | emoji | 32 |
   | each label | 80 characters, at most 20 per gloss |
   | tags | 50 |
   | examples | 50, each text/translation/note 2000 |
   | subsenses per gloss | 50 |
   | glosses per part of speech | 200 |
   | parts of speech | 20 |
   | forms | 50, each 120 |
   | cognates | 200 |
   | borrowings | 50 |
   | etymology_link_ids | 100 |
   | synonym_ids | 200 |

   Also limit the total number of glosses in one save to 500, and new languages created per save to 20.
2. Lower `DATA_UPLOAD_MAX_MEMORY_SIZE` to `512 * 1024` (Caddy already limits bodies to 1 MB; see H2).
3. Make `_utf16` linear: build one index over the mentions in order.
4. Linked entries in `serialize_entry` get a light queryset: the headword and first gloss only, not their own links. Cap the derivatives shown on the detail page, e.g. 200 plus a count.
5. Move `_check_language_later`'s scan over every etymology out of the request, into the background checker (M9).

### M2. Expanding optional parts of a form takes exponential time [INJ-2]
**Where:** `dictionary/text.py:33-56`, `expand_form`. It runs on every save (`refresh_search`, inside the write transaction) and in `LinkIndex`.

**Why:** each optional group `()`, `(a)` or `{a,a}` doubles the work. The 32-result cap never triggers, because duplicate results are merged.

**Verified:** saving `x` followed by n `()` pairs took:

| Pairs | Save time |
|---|---|
| 16 | 0.2 s |
| 18 | 0.74 s |
| 20 | 2.85 s |
| 22 | about 11 s, holding the write lock |

Re-checked directly: 0.37 s at 18 pairs. A 120-character headword can hold 59 pairs and would never finish.

**Fix:**
- Expand iteratively, de-duplicating at each step.
- Stop once there are more than 64 partial results, and keep the form unexpanded in that case.
- Limit forms as in M1.

**Test to add:** 59 empty pairs finish in under 50 ms.

### M3. Public API docs, which load an unpinned script from a CDN [AUTH-7, DEP-3]
**Where:** `backend/config/api.py:7`. django-ninja serves docs by default.

**Verified:** `/api/docs` and `/api/openapi.json` return 200 with DEBUG off. The docs page loads `swagger-ui-dist@5` from jsdelivr with no integrity check, on the app's own origin. If that package or the CDN were compromised, its script would run with a signed-in editor's session.

**Fix:**
```python
api = NinjaAPI(..., docs_url="/docs" if settings.DEBUG else None,
                    openapi_url="/openapi.json" if settings.DEBUG else None)
```

### M4. Markdown notes allow restyling the page and fake sign-in forms [INJ-1]
**Where:** `frontend/src/lib/markdown.js:20-21` calls DOMPurify with its default settings. The result is shown with `v-html` in `EntryDetail.vue` and in the editor preview.

**Verified in Firefox:** no script ran. Every attempt failed: `javascript:` and `data:` links, `onerror`, SVG, mXSS, iframes. But these get through:

- `<style>`, which restyles the whole site;
- `style=` attributes, including a full-screen invisible link over the page;
- `<form action="https://elsewhere">` with password inputs, which could capture another editor's password and live 2FA code;
- external `<img>`, which tells another site each visitor's IP address.

An editor account is needed, but the result reaches every visitor and every other editor.

**Fix:**
```js
DOMPurify.sanitize(html, {
  ALLOWED_TAGS: ['p','br','strong','em','del','code','pre','blockquote','ul','ol','li','a',
                 'h1','h2','h3','h4','h5','h6','hr','table','thead','tbody','tr','th','td','sup','sub'],
  ALLOWED_ATTR: ['href','title','target','rel'],
  ALLOWED_URI_REGEXP: /^(?:https?:|mailto:|\/(?!\/)|#)/i,
})
```
Alternatively, make marked escape raw HTML. Add the CSP from M5 as a second layer.

### M5. No Content-Security-Policy [DEP-2, DEP-10]
**Where:** `frontend/Caddyfile:32-38`. That header block already applies to `/api` and `/admin` responses.

**Checked against the built bundle:**
- No inline scripts, no `eval`, no third-party requests.
- Carbon uses `adoptedStyleSheets`.
- Vue templates contain some `style="…"` attributes, so styles need `'unsafe-inline'`.

**Fix:** add these headers, starting with `Content-Security-Policy-Report-Only`. Click through every view with the browser console open, then switch to the enforcing header.
```
Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
Strict-Transport-Security "max-age=31536000"
Cross-Origin-Opener-Policy same-origin
```

### M6. Production logs no errors [DEP-4, ROB-6]
**Where:** `config/settings.py` has no `LOGGING` and no `ADMINS`.

**Verified:** every 500 the audits caused was invisible. That includes "database is locked", the integer overflows and the worker timeouts. Only gunicorn's access line was written.

**What's fine:** error *responses* leak nothing — generic pages, no tracebacks, no paths.

**Fix:**
```python
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django.security.DisallowedHost": {"handlers": [], "propagate": False},
        "dictionary": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "accounts": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
```
Coolify shows container logs. Optionally add Sentry or GlitchTip with `send_default_pii=False`. Also log login failures and lockouts, with the username and IP, at WARNING.

### M7. Backups and recovery aren't set up [DEP-5, LOG-6]
**Where:** `README.md:128-135` and `backend/docker-entrypoint.sh`.

**The problem:** one SQLite file in one volume holds everything: the whole dictionary, the 2FA secrets and the secret key.
- Coolify's scheduled backups, as far as can be told, cover only databases Coolify manages, not compose volumes.
- The README's snapshot command writes into the same volume.
- The database runs in WAL mode (verified), so copying `db.sqlite3` while the app runs isn't safe.
- Migrations run on every start with no backup first. A failed migration crash-loops the backend and takes the site down.

**Related [LOG-6]:** `import_sheets --replace` deletes everything made in the app, including every revision. Its help text mentions only entries and tags.

**Plan:**
1. **Nightly backup:** a Coolify Scheduled Task in the backend container runs
   `python -c "import sqlite3,datetime;s=sqlite3.connect('/data/db.sqlite3');d=sqlite3.connect(f'/data/backups/db-{datetime.date.today()}.sqlite3');s.backup(d)"`
   and deletes copies older than 14 days. Better: add a `manage.py backup_db` command that does this.
2. **Off the host:** a host cron job or systemd timer copies `/data/backups` elsewhere with restic, rclone or borg, encrypted. The backups contain 2FA secrets.
3. **Before migrations:** `docker-entrypoint.sh` takes the same snapshot when `migrate --check` reports pending migrations, keeping the last 5.
4. **Restore drill before launch:**
   1. Stop the app.
   2. Copy the backup over `db.sqlite3`.
   3. Delete the `-wal` and `-shm` files.
   4. Start the app, then check `/api/health` and a login.
5. **Secret key:** set `GARINA_SECRET_KEY` as a Coolify secret, so the key survives losing the volume.
6. **`import_sheets --replace`:** refuse when revisions or app-created entries exist, unless `--discard-app-edits` is also given. Write a `VACUUM INTO` backup first, and never delete revisions.

### M8. Login throttle bugs: lockout too short, races, and anyone can lock an editor out [AUTH-2, AUTH-3, AUTH-4, AUTH-6, DEP-11, ROB-12]
**Where:** `accounts/security.py:56-68` and `accounts/api.py`.

**Verified:**
- **Too short:** the file cache's `incr()` rewrites the counter with the default 300 s timeout. The lockout lasts 5 minutes, although the message says 15.
- **Races:** the code checks before it counts. 15 parallel wrong logins got 14 real password checks, against a limit of 5.
- **Lockout by others:** the per-username counter counts failures from every IP. Anyone who knows an editor's username can keep them locked out.
- **Password change:** `POST /auth/password` doesn't throttle wrong `current_password` values. This needs a hijacked, already verified session.

**From code:** the file cache holds 300 entries by default. Past that, it deletes about a third of its entries at random, so many fake-username attempts can wipe the counters.

**Fix:**
- Write the counter with `cache.set(key, n + 1, LOGIN_WINDOW_SECONDS)`, or call `cache.touch()` after `incr`. Better still, keep throttle state in a small database table.
- Count first, then compare (increment, then refuse if over the limit).
- Lock on (username, IP) after 5 failures. Use only a higher, global per-username limit (e.g. 50 per hour) with an increasing delay rather than a hard lock.
- Apply the same throttle to `/auth/password`.
- Raise the cache's `MAX_ENTRIES` to 100000 if the cache is kept.

### M9. Background Wiktionary checks: one thread per save, no limit, no de-duplication [ROB-7]
**Where:** `wiktionary.py:272-289` (`check_later`) and `232-269` (`check`).

**Simulated (network replaced):** an etymology with 20,000 mentions led to 10 saves starting 10 threads at once. Projected: about 800 Wiktionary requests and 16 minutes per thread. Repeated saves of the same entry check everything again. Results are written one row at a time, competing for the write lock. Errors are logged, but see M6.

M1's size limits reduce this to a couple of requests per save. The structure is still fragile, and hammering Wikimedia could get the server's IP blocked.

**Fix:**
- Process checks one at a time, in a single long-lived worker thread fed by a de-duplicating queue.
- Better: record unchecked pages as "pending" rows, and have `manage.py check_wiktionary --pending` drain them every few minutes from a Coolify Scheduled Task. That survives worker restarts and gives Wikimedia a single, polite stream of requests.
- Cap the pages handled per call (100), and write results with `bulk_create(update_conflicts=True)`.

### M10. Revisions can't restore anything, and imported entries have no "before" state [LOG-2, LOG-16]
**Where:** `services.py:627-642`, `import_sheets.py:459`.

**The problems:**
- Snapshots are taken *after* a save. The ~6,500 imported entries have no revisions, so the first mistaken edit to one of them can't be undone.
- Nothing shows, compares or restores a snapshot.
- Some changes write no revision at all:
  - links removed when another entry is deleted;
  - the other side of a synonym;
  - language ignore and merge;
  - deleting a tag;
  - the management commands.
- Deleting an entry sets `entry_id` to NULL on its earlier revisions, so they can't be found by entry any more.

**Fix:**
- Before the first update of an entry that has no revisions, write a "baseline" revision.
- Store a plain `entry_number` integer on each revision, so a deleted entry's history stays findable.
- Add `GET /entries/{id}/revisions/{rev}` and a "restore this version" action that maps the snapshot back to `EntryIn`. For deleted entries, re-create the entry with its old number and re-link `snapshot["derivatives"]`.

### M11. Deleting an entry or ignoring a language silently changes other data [LOG-4, LOG-5]
**Verified:**
- **Deleting an entry** strips it from other entries' etymology links and synonyms. For an affix that can be hundreds of words. Those entries get no revision, and the confirmation doesn't mention it.
- **Ignoring a language, then restoring it,** permanently loses hand-set borrowings. Restore only re-detects borrowings from the etymology text, although the dialog says "You can restore it later". Neither endpoint runs in a transaction.

**Fix:**
- Show the derivative and synonym counts in the delete confirmation. Return 409 unless `force=true` when derivatives exist. Write revisions for the affected entries.
- Ignoring a language should keep the removed `(entry, kind, order)` rows, or just filter them out instead of deleting them, so restore brings them back. Wrap both endpoints in `transaction.atomic()`.

---

## Low

### L1. Duplicate ids in a save request corrupt the sense tree [LOG-3]
**Verified:**
- A gloss listed as its own sub-sense, or two glosses listed under each other, makes them disappear from the API. The next save from the editor then deletes them.
- A duplicate part-of-speech id merges two parts of speech.
- The server doesn't enforce a depth limit (200 levels were stored).

The bundled editor can't send such requests. This needs a broken or malicious client.

**Fix:** track the ids already seen, per type, in `save_entry`, and reject repeats. Enforce depth ≤ 3 in `save_gloss`.

### L2. Saves that omit some lists delete them [LOG-7]
A PUT without `cognates`, `borrowings` or `etymology_link_ids` deletes all of them. `synonym_ids` and `see_also` already treat a missing field as "leave unchanged".

**Fix:** make these three `| None = None` too, and skip them when None.

### L3. Choosing a number on create: race and wrong "next free" hint [LOG-8, LOG-9, INJ-8]
**The problems:**
- **Race:** the free-number check happens before the transaction. Today a race gives a 500, not an overwrite, but only because of an unrelated NOT NULL constraint.
- **Wrong hint:** "next free number" shows max(id)+1, i.e. #6508, but SQLite's AUTOINCREMENT counter is at 9007, so the entry actually gets #9008.
- **Permanent jump:** a typo like `2000000000` makes every later automatic number jump past it, even after the entry is deleted.

**Fix:**
- Save with `force_insert=True` and turn `IntegrityError` into 409.
- Read `sqlite_sequence` in `next_free_id()`.
- Require explicit confirmation for a chosen number above the next free one.

### L4. The editor's 2FA check tries every code against every device [AUTH-5]
**Where:** `accounts/api.py:100-105`.

**Verified:** each wrong code counts as a failure on both the authenticator app and the backup codes. Straight after a typo, a valid backup code was rejected with a misleading "check your clock" message.

**Fix:**
- Pick the device by the code's shape: 6 digits means the authenticator app, 10 hex characters means a backup code.
- Check `verify_is_allowed()` and return 429 with the wait time.

### L5. Expensive anonymous reads have no rate limit or caching [ROB-4]
**Verified:** about 20 requests/s of heavy but legitimate list queries saturates the 3 workers, with a median of 1.5 s. This was measured on a fast laptop, so a small VPS will be slower. The light mix reaches about 175 requests/s.

**Fix:**
- A per-IP rate limit at the edge. Coolify/Traefik middleware labels are the simplest:
  ```
  traefik.http.middlewares.garina-rl.ratelimit.average=10
  traefik.http.middlewares.garina-rl.ratelimit.burst=40
  ```
  Alternatively, the `caddy-ratelimit` module or django-ninja throttles.
- Cache `/api/meta` and `/api/stats` for 60 s.
- Skip the full `COUNT(*)` when `offset > 0`.

### L6. Integers beyond 64 bits give 500 [INJ-6, ROB-8]
**Verified:**
- Anonymous: `?offset=99999999999999999999` and `?formed_with=…` return 500.
- Editors: oversized ids in the link lists do the same.

**Fix:** bound them all: `offset` with `Field(0, ge=0, le=1_000_000)`, and `formed_with`, ids and list items with `ge=1, le=2**31`.

### L7. A very long gloss freezes visitors' browsers [INJ-4]
**Where:** `frontend/src/lib/format.js:31`. The regex `/(\[[^\]]*\])/g` is quadratic on a run of `[` characters.

**Verified:** a gloss of 120,000 `[` blocked Firefox for 3.6 s in the list and 10.8 s on the entry page.

**Fix:** use `/(\[[^\[\]]*\])/g` (and the same at `format.js:54` and `text.py:22`), plus M1's length limits.

### L8. Built assets break after a redeploy [DEP-6]
**Verified:** a missing `/assets/*.js` file returns `index.html` with a one-year `immutable` cache header. After a deploy, a browser with the old page open gets HTML instead of JavaScript and the view breaks, and that broken response is then cached.

**Fix:**
- Serve `/assets/*` from their own `handle`, without the `try_files` fallback, so missing files return 404.
- Give `index.html` the header `Cache-Control: no-cache`.
- Optionally, reload the page when a lazy-loaded chunk fails to load.

### L9. Container hardening [DEP-7, DEP-12]
**Verified:**
- Caddy runs as root.
- The backend's code is owned by the app user, so a compromised worker could rewrite it.
- `uv` and `pip` remain in the runtime image.
- Base images use floating tags.

**Fix:**
- Caddy: `USER 1000:1000`. It already has `cap_net_bind_service`, and it was tested working that way.
- `COPY --chown=root:root backend/ /app/backend/`.
- Pin base images by digest, and keep them current with Renovate or a monthly redeploy.

### L10. Host settings rely on Coolify's automatic variables [DEP-8]
If `SERVICE_FQDN_WEB` is missing, or includes the scheme (as in older Coolify versions), every API call returns 400.

**Fix:** set `GARINA_ALLOWED_HOSTS` and `GARINA_CSRF_TRUSTED_ORIGINS` explicitly in Coolify (see the checklist).

### L11. Logs lack the real client IP [DEP-9]
Gunicorn logs Caddy's address for every request, and Caddy has no access log.

**Fix:** use the access-log format `'%({x-real-ip}i)s %(t)s "%(r)s" %(s)s %(b)s %(L)ss'`. IP addresses are personal data, so cap log size and retention (Docker `max-size` / `max-file`).

### L12. Unicode isn't normalised on input [LOG-12]
**Verified:**
- NFD and NFC spellings of the same headword aren't treated as homonyms.
- `starts=Ā` finds nothing, while `starts=ā` works.
- Glosses in non-Latin scripts get an empty sort key.
- A headword consisting of only a combining mark is accepted.

The real data has 430 etymologies and 46 glosses with decomposed characters, mostly PIE ḱ/ǵ. That is harmless today.

**Fix:**
- NFC-normalise in `_clean`, plus a data migration for existing text.
- Lowercase the letter-range filters.
- Change `meaning_sort_key` to strip `^[\W_]+` only.
- Reject headwords whose sort key is empty.

### L13. Smaller data issues [LOG-11, LOG-14, LOG-15]
**The problems:**
- **Empty language names:** a language can be renamed to whitespace, which gives an empty name and breaks its links.
- **Labels:** labels created from the editor always get the kind "other", and "Poetic" and "poetic" become two separate labels.
- **Re-added links:** `link_synonyms` and `detect_borrowings` re-add links that an editor had removed. This is documented in the commands but invisible in the app.

**Fix:**
- Strip language names and reject empty ones.
- Look labels up case-insensitively, and give new labels the right kind with `label_kind()`.
- Record removed pairs and have both commands skip them; or just keep the documentation.

---

## Info

- **I1. The client-IP chain is sound** [DEP-13, AUTH-9]. Verified: Caddy takes the right-most address that isn't a trusted proxy and overwrites any `X-Real-IP` sent by the client, so prepending forged `X-Forwarded-For` entries gains nothing. Putting Cloudflare's proxy in front would change this: every client would appear as a Cloudflare IP, and the per-IP limits would become global.
- **I2. Sessions last 14 days with no idle timeout** [AUTH-10]. Consider a shorter `SESSION_COOKIE_AGE` for editors, e.g. 3 days, with `SESSION_SAVE_EVERY_REQUEST`.
- **I3. Some sign-in responses reveal a correct password** [AUTH-8]. An account with no 2FA device gets a distinct 403 that confirms the password. Such accounts can't edit anything.
- **I4. Healthcheck coupling** [DEP-14, ROB-10]. `web`'s healthcheck depends on the backend's. When the backend is busy or down, the whole site, the static app included, is marked unhealthy. Probe `/` for `web`, and use `retries: 5`.
- **I5. Repository hygiene** [DEP-15]. Use `backend/db.sqlite3*` in `.gitignore` to cover the `-wal` and `-shm` files. Before pushing the repository for Coolify, check that `db.sqlite3`, `.env` and `backend/.cache` aren't committed. The images were verified clean.
- **I6. Dependencies** [DEP-16]. `npm audit` (205 packages) and `pip-audit` found **no known vulnerabilities**. Django 6.1 is not a long-term-support release, so plan the move to 6.2 LTS within about a year.
- **I7. The infinite scroll uses offsets** [LOG-17]. Rows can be duplicated or skipped while entries change. This affects display only.
- **I8. First deployment** [AUTH-12]. There are no user accounts yet. Create editors with `manage.py create_editor`, not `createsuperuser`.

---

## What was checked and is fine

**Sign-in, permissions and sessions:**
- **Editor endpoints:** every one requires a 2FA-verified session. A password-only session gets 401.
- **Sign-in steps:** they can't be skipped, used one-time codes can't be replayed, and backup codes work only once.
- **Sessions:** the session ID changes at both sign-in steps. Logout ends the session on the server. A password change signs out all other sessions.
- **CSRF:** enforced on every state-changing endpoint, including Origin checks. No CORS headers are sent.
- **Cookies:** `Secure`, `SameSite=Lax`, and the session cookie is `HttpOnly`.
- **Editor-only data:** `needs_review`, `review_note` and revisions aren't visible to the public, can't be filtered on, and can't be inferred.
- **Usernames can't be discovered:** identical messages and timing whether the user exists or not.
- **Passwords:** a 12-character minimum plus Django's validators.

**Injection and untrusted input:**
- **No script injection anywhere.** Payloads in every text field rendered as plain text. The only `v-html` uses are Markdown notes (M4) and static icons.
- **Links:** `safe_url` (server) and `safeUrl` (client) rejected every bypass tried: mixed-case schemes, leading spaces, `https:evil`, `//`, `data:`, newlines, U+2028. All new-tab links have `noopener noreferrer`.
- **No SQL injection.** All queries go through the ORM, sort and filter keys are checked against fixed lists, and search input is escaped.
- **No mass assignment.** Nested ids from another entry are ignored, and the other entry is untouched.
- **No SSRF.** Wiktionary requests go to a fixed host with encoded parameters.
- **Not present at all:** open redirects, header injection, path traversal, unsafe deserialisation, CSV/JSON export.

**Deployment and configuration:**
- **Debug and secret key:** DEBUG is pinned off. Production refuses to start without a secret key, which is stored with mode 0600 and never in an image.
- **Hosts:** unknown and malformed hosts get 400, and `X-Forwarded-Host` is ignored.
- **Exposure:** no ports are published in production, and Caddy's admin API is off.
- **Images:** contain no source maps, dotfiles, `.env` or database.
- **Users:** the backend runs as uid 1000.
- **Builds:** lockfiles are enforced, and the frontend tests run in the image build.
- **Databases and migrations:** SQLite runs in WAL mode with IMMEDIATE transactions. Migrations apply cleanly from zero and in reverse, and there is no model drift.

**Behaviour under load and bad input:**
- **Page sizes are capped:** 200 per list page, 50 for lookup.
- **Sorts:** every sort key, in both directions, stays under 240 ms.
- **Malformed input** gives clean 400 or 422 responses.
- **Request limits:** over-long URLs and headers are refused (414/431), and bodies over 2.5 MB are refused.
- **No "database is locked" errors** with normal-sized entries, even with 6–8 editors saving at once during heavy reads.

**Logic and data integrity:**
- **`save_entry` is all-or-nothing:** a validation error late in a save leaves the entry unchanged.
- **Sub-senses** always stay in the same part of speech.
- **The cognate tree** can't contain cycles.
- **Merging languages** handles cognates correctly.
- **The editor's form:** every editable field survives loading and saving. This held for every entry in the real data.
- **`link_synonyms` and `detect_borrowings`** only add links, and running them again adds nothing.
- **`import_sheets`** without `--replace` refuses to run over existing data.

**Tests:** 48 backend tests and 2 frontend tests pass.

---

## Pre-deployment checklist for Coolify

1. **Domain:** give the `web` service `https://<your domain>`, with the HTTPS redirect on.
2. **Environment variables:**
   - `GARINA_ALLOWED_HOSTS=<your domain>`
   - `GARINA_CSRF_TRUSTED_ORIGINS=https://<your domain>`
   - `GARINA_SECRET_KEY=<64 random characters>`, marked as a secret
   - Leave `GARINA_HSTS_SECONDS` at its default and raise it later.
   - Optionally `GARINA_WIKTIONARY_CONTACT`.
   - Never set `GARINA_DEBUG`.
3. **Phase 0 fixes** (above) are merged and deployed.
4. **Backups:** the nightly scheduled task, the encrypted off-host copy and the pre-migration snapshot are in place, and one restore has been rehearsed.
5. **After the first deploy, check:**
   - `curl -sI https://<domain>/` shows the CSP and HSTS headers and no `Server` header.
   - `/api/health` returns 200.
   - `/api/docs` and `/api/openapi.json` return 404.
   - `/admin/` returns 404, or is allowlisted.
   - Plain `http://` redirects to `https://`.
   - Inside the backend container, `manage.py check --deploy` shows at most W008 (the HTTPS redirect is done by Traefik).
   - A 2FA login works, and the cookies are `Secure`.
6. **Accounts:** create editors with `manage.py create_editor` and set up their authenticator apps.
7. **Maintenance:** redeploy monthly for OS and base-image updates, and keep Coolify and Traefik updated. Watch the size of the `/data` volume.

## After launch

**Phase 1, the first weeks:**
- Restoring revisions, with baselines (M10).
- Safer deletes and language ignore (M11).
- The background Wiktionary queue (M9).
- Rate limiting and caching (L5).
- Rejecting duplicate ids (L1).
- Partial saves keep omitted lists (L2).
- Chosen-number fixes (L3).
- Choosing the 2FA device by the code's shape (L4).
- Asset caching (L8).
- Container hardening (L9).
- Real IPs in logs (L11).

**Phase 2, hardening:**
- Unicode normalisation (L12).
- The smaller data issues (L13).
- A shorter session lifetime (I2).
- Healthchecks (I4).
- Moving to Django 6.2 LTS (I6).

**Tests to add as part of these fixes:**
- **Backend:**
  - stale-update conflict (including synonyms);
  - duplicate ids and cycles are rejected;
  - the depth limit;
  - cross-entry ids (correct today, but untested);
  - rollback of a failed save;
  - what deleting an entry does to other entries;
  - ignore → restore keeps borrowings;
  - `import --replace` refuses to wipe app edits;
  - a PUT without the optional lists keeps them;
  - a chosen number never overwrites an entry;
  - update after delete gives 404;
  - search fields are refreshed after reordering;
  - snapshots are complete compared with `EntryOut`;
  - `check_wiktionary` pruning with the network mocked;
  - Unicode edge cases;
  - performance limits for `expand_form` and `_utf16`;
  - input size limits;
  - the throttle window and races;
  - the admin is closed in production;
  - `/api/docs` is off in production.
- **Frontend:** an `editing.test.js` covering:
  - the `toPayload(toForm(x))` round trip;
  - pruning of the cognate tree;
  - `validate()` matching the server's rules;
  - `splitForms`;
  - indent/outdent depth.
