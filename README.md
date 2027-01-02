# garina: the Oderian dictionary

A searchable, editable dictionary of Oderian, from Classical Oderian (ca. 600 BC) to Neo-Oderian, with
the history and grammar of the language, articles on its speakers' culture, an encyclopedia, and translations and original works.

- `backend/`: Django with django-ninja (JSON API at `/api/`, interactive docs at `/api/docs` in development)
- `frontend/`: Vue 3 + Vite, with its own interface on Tailwind CSS (colours, type and shapes are set in `src/styles/theme.css`)
- `mcp-server/`: lets AI assistants look words up (see [AI assistants](#ai-assistants-mcp))

Anyone can browse and search. Only editors who have signed in with a password **and** a
second factor (an authenticator-app or emailed code) can change anything. There is no public registration.

## Data model

```
Entry            one etymology (homonyms with different origins are separate entries)
├─ kind          word, or affix (prefix/suffix: its parts of speech describe the words it forms)
├─ other forms   further spellings (-is: -i, -us, -u)
├─ Recording     the headword spoken (example sentences and citations can have one too)
├─ VarietyForms  what the word is in a Variety (dialect) of Oderian, one or more forms
├─ notes, etymology (free text) + links to the entries it derives from;
│                words in other languages in it (latin professor) link to Wiktionary pages
├─ Borrowing     borrowed from / calque of a Language (agk, latin, romani …; renamable, mergeable)
├─ synonyms      other entries with the same meaning, linked one by one (both ways)
├─ see also      other entries, linked the same way as synonyms; and SeeAlso: articles and other sites
├─ WordGroup     words that belong together, as synonyms or under “See also”: each is linked to all the others
├─ Cognate       a related word in another Language (Proto-Celtic *abūl ↳ Welsh afal), linked to Wiktionary
├─ date_added    the date the word was coined (from the sheets' “deinas” column)
└─ PartOfSpeech  aktis, plus gender (nouns…) or transitivity (verbs), stem (qrtus), irregular stems and forms
   └─ Gloss      one meaning: emoji, text, labels, topics (tags)
      ├─ first_period … last_period   (empty last period = still in use)
      ├─ date_added, note, sense origin
      ├─ sub-senses (nested glosses)
      ├─ Example sentences
      └─ Citations: passages from texts, each with its source, and date, author,
         place in the source, link and note where known
```

**Declension and conjugation** (`backend/dictionary/inflection.py`, `conjugation.py`): the forms of nouns, adjectives, pronouns and
determiners are worked out from the word, its gender and its stem type, by the rules on the Grammar page (which is only
text: changing it changes no rules). Irregular stems and forms, and words that are only plural, are in
`PartOfSpeech.irregular` and `.number`. Adjectives, determiners without a gender (or “variable”) and “variable” pronouns have
forms for all three genders. The feminine and neuter can have endings and stems of their own, in `.irregular["by_gender"]`: faus, faw-, but
feminine fawā. Adjectives in -nts have feminines in -ntī without that. A consonant stem that has no stem given gets one automatically (fatār, fatar-).
Personal pronouns (mī) are the pronouns with neither gender nor stem type. They have all their forms given, and a table of
their own without numbers; only the genitive can have another form for the neuter (mēn, men). Their possessive determiner (mēn) is in
`.irregular["possessive"]`, and declined as a consonant stem. Other pronouns (alnas) are declined like nouns.
The old notes (nsaditis, `.inflection_notes`) are only there for editors to read. A word whose
entry says too little, or something the rules don't understand, gets no table.

Verbs are conjugated by their infinitive, and as stative verbs only if their transitivity says so. `PartOfSpeech.stative_past`
marks those with a stative past (saqa); stems of the plural, of that past, of the moods and of the participles, and single forms, are in `.irregular` too. A verb
formed from another (by its etymology, and ending in it: awistaitei) has the same irregular stems and forms unless it has its own.

The search finds words by all these forms, if typed in full (`backend/dictionary/form_index.py`): those of the tables, and
the cases of participles.

Numerals have no cases or numbers, and mostly one form. The few with forms for gender (dwai, dwās, dwā) have them in
`.irregular`.

The tables are stored with the words (`backend/dictionary/paradigms.py`), and remade when an entry is saved and, if the
rules have changed, when the server starts.

```sh
manage.py inflection_report                   # how many words have tables, and which need a look, and why
manage.py inflection_report --words knais     # a word's tables
manage.py refresh_inflections --mark-review   # mark those that need a look for review (once, after an import, say); “--mark-review verb”: only verbs
```

An entry's period is the earliest period of its glosses. Periods (classical, biblical, mediæval,
neo) are seeded by a migration.

Beside the entries stands the **encyclopedia** (`backend/wiki`): `Article` (title, address, Markdown text,
topics as its categories), linked from entries under “See also”. Articles in English are in a section of their own, **Culture**
(`Article.section`). See [The encyclopedia](#the-encyclopedia) and [Culture](#culture).

The site's longer texts are in `backend/library`: `Page` (About, Grammar), `Work` (translations and
original works) and `Author` (who wrote or translated them). See [Pages and works](#pages-and-works).

## Filtering by typing

In the search of the word list, a filter's name and a colon suggest its values: `topic:fi`, `pos:noun`, `from:latin`, `has:examples`,
`starts:kal`. The one picked (Enter or a click) becomes a filter, and leaves the search. `:` alone lists all the names. They
are in `frontend/src/lib/shorthand.js`; the values are those of the “Filter” panel (`columns.js`), which also has the one filter that
cannot be typed, the date a word was coined.

## The homepage

`/` (`frontend/src/views/HomeView.vue`) leads to every part of the site; the word list is at `/dictionary`. Links
to the word list from when it was at `/` (`/?q=…`, `/?period=…`) still lead to it.

- **Word of the day** (`backend/dictionary/daily.py`): the first visit of a day picks a word and keeps it
  (`WordOfDay`); no cron job is needed. Days are Oderian: the word changes with the calendar's date, at dusk by the
  visitor's clock (`frontend/src/lib/night.js`). It is a word of the standard language that needs no review, has no
  derogatory, vulgar or sexual meaning, and was not the word of a day in the last two years. Editors can queue words
  for days to come, or replace today's, at `/word-of-the-day` (under Admin).
- **A sentence for today**: the translated example sentences of words, in turn.
- **Calendar** (`CalendarWidget.vue`, `frontend/src/lib/calendar.js`): the Oderian date, which counts nights from dusk to
  dusk (18:00 on the visitor's clock, a simplification). Months begin with the real new moon, and jeqlā is the one with the December solstice (`astronomy-engine` works
  both out in the browser). What the editors have not confirmed is in constants marked so. Still open, with slots in
  `calendar.js`: words for the time of day and the season. Also open: how
  years are counted (none is shown), feasts.
- **Map** (`RiverMap.vue`): coast and rivers follow the real ones with east at the top, as on the map of the About page, but
  only straight or at 45 degrees with rounded corners, like the Thames on the map of the London Underground. `node scripts/make-river-map.mjs <folder>` makes `src/lib/riverMapData.js` from two files of Natural Earth
  (public domain; named in the script). Names and where they stand are in `src/lib/riverMap.js`, each with the number of
  its entry. Peoples are placed only roughly, and sized by importance (1 to 3), after the editors' map of Europe. The map can be dragged, as far as `BOUNDS`.

## Varieties

A `Variety` is a dialect of Oderian beside the standard language. It has a name, an address and a
page about it (`/variety/<address>`) in the encyclopedia's Markdown. The About page lists the varieties, below its text;
editors add them there, or while editing a word.

A word's forms in varieties are entered under its other forms, and shown below the word, each
variety linking to its page. Search finds the word by them. They are saved as typed, with macrons
for acutes, like the rest of Oderian (see below). Etymologies do not link to them.

A word that belongs to a variety altogether, or a meaning a word only has there, is marked with it
(`Entry.varieties`, `Gloss.varieties`; one or several). When two entries of different varieties are
merged, the marks go to their meanings, so that neither changes variety.

The word list can be shown in a variety (`?variety=<address>`), chosen under “Filter”: words
with a form in it are then shown, sorted and filtered by that form (the standard word is in its
tooltip), and words of other varieties are left out. “Only words of this variety” (`variety_only=1`) also
leaves out standard words without a form or meaning in it. A variety's page links to its words this way.

Deleting a variety deletes the forms in it too; words and meanings marked with it stay, unmarked.
Its page has no revision history of its own.

## The word list as a spreadsheet

Under Settings, “List view” shows the word list as a spreadsheet instead (`frontend/src/components/WordSheet.vue`):
the full width of the window, a line for each word, with its etymology, topics, number and date in columns
of their own. A click on a heading sorts by it. The columns are in `sheetColumns()` in `frontend/src/lib/columns.js`.

“Default order” chooses what the word list is sorted by when its address names no `sort`: alphabetically, or
the highest entry numbers first (`DEFAULT_SORTS` in the same file). Searches are still sorted by relevance.

## Spelling

Oderian is normally written and stored in the classical spelling (macrons, w and j, f). Visitors can choose
another in the Settings, kept in their browser: medieval (acutes, u and i for w and j), and p for f.
Only the site's display changes (`frontend/src/lib/oderian.js`, `settings.js`): wrap Oderian text in
`oderian(…)` where it is shown, never where it is saved or compared. Editing forms always show the
stored spelling.

When an editor saves, what they typed is kept as it is, except that acutes become macrons
(`backend/dictionary/spelling.py`): á → ā in headwords, other forms, forms in varieties, irregular
forms, examples, citations and captions with a translation; in etymologies and links to entries, only in words
the dictionary knows. A p stays a p, also when the editor has chosen to see f as p, so type f where
f is meant. Searches still find *fātar* by *patar* for visitors who see it that way.

## AI assistants (MCP)

`mcp-server/` is a [Model Context Protocol](https://modelcontextprotocol.io) server. Add
`https://<the site's domain>/mcp` as a custom connector (no sign-in) in Claude or another MCP
client, e.g. `claude mcp add --transport http oderian https://dictionary.wadgaris.org/mcp`.

Its tools: `search_words`, `get_entry`, `list_varieties`, `search_wiki` and `get_article`.

- **Read-only:** it only sends anonymous GET requests to the public API, so it sees what any visitor
  sees. It has no credentials, and its container has no access to the data volume.
- **Limited:** all assistants together get 5 API requests a second (20 at once), so that they cannot
  slow the site down; past that they are told to wait. The numbers are at the top of
  `garina_mcp.py`. The count is kept in the process, so run only one.
- **Private:** neither its log nor Caddy's shows what was looked up, but the backend's access log has
  its requests, with `mcp` for the address.
- A new part of speech or period must be added to the choices of `search_words` too.

To take it off the air, stop the `mcp` container: the site works without it.

## Development

Needs Python 3.14 with [uv](https://docs.astral.sh/uv/), and Node 24 with [pnpm](https://pnpm.io)
(`corepack enable` installs the right version).

```sh
# backend
cd backend
export GARINA_DEBUG=1
uv run python manage.py migrate
uv run python manage.py import_sheets --classical ../oderian.csv --neo ../neo-oderian.csv \
    --classical-derivations ../classical-derivations.csv --neo-derivations ../neo-derivations.csv
uv run python manage.py create_editor yourname      # asks for a password, shows a QR code to scan
uv run python manage.py runserver                   # http://127.0.0.1:8000

# frontend (second terminal)
cd frontend
pnpm install
pnpm dev                                             # http://localhost:5173, proxies /api to :8000

# MCP server, if you need it (third terminal)
cd mcp-server
uv run uvicorn garina_mcp:create_app --factory --port 8001   # also at http://localhost:5173/mcp
```

Tests: `uv run python manage.py test` in `backend/`, `pnpm test` in `frontend/`,
`uv run python -m unittest` in `mcp-server/`.

## Docker

Three compose files:

| file | for |
|---|---|
| `docker-compose.yml` | production / Coolify: gunicorn + Caddy, no published ports |
| `docker-compose.local.yml` | add-on to run the production stack locally on http://localhost:8080 |
| `docker-compose.dev.yml` | development with live reload (Django runserver + Vite) |

### Local setup

```sh
cp .env.example .env        # once; git ignores .env
docker compose up --build   # starts the development stack
```

Open the app at http://localhost:5173. Port 8000 is only the API; its `/` redirects to the app.

Docker Compose reads `.env` automatically. Its `COMPOSE_FILE` line selects `docker-compose.dev.yml`,
so every `docker compose …` command in this folder uses the dev stack. To try the production stack
instead, switch `COMPOSE_FILE` to the commented-out line in `.env`. The dev host ports can also be
changed there (`GARINA_DEV_FRONTEND_PORT`, `GARINA_DEV_BACKEND_PORT`). An explicit `-f` always
overrides `.env`. Coolify ignores this file because it deploys `docker-compose.yml` directly.

### Development with live reload

- App with hot reload: http://localhost:5173. API docs: http://localhost:8000/api/docs
- `backend/` and `frontend/` are mounted into the containers, so edits apply immediately.
- The database lives in the `dev-data` volume. Remove it with `down -v`.
- After changing `package.json` or `pyproject.toml`, rebuild with
  `docker compose up --build --renew-anon-volumes`.

Management commands (CSV files placed in `backend/` are visible in the container):

```sh
docker compose exec backend python manage.py import_sheets \
    --classical oderian.csv --neo neo-oderian.csv \
    --classical-derivations classical-derivations.csv --neo-derivations neo-derivations.csv
docker compose exec backend python manage.py create_editor yourname
```

### Production stack locally

```sh
docker compose -f docker-compose.yml -f docker-compose.local.yml up --build
```

(or set `COMPOSE_FILE=docker-compose.yml:docker-compose.local.yml` in `.env`).

### Deploying with Coolify

1. Create a resource of type **Docker Compose** from the Git repository. Set Base Directory `/` and
   Docker Compose Location `/docker-compose.yml`.
2. Under **Domains**, give the `web` service your domain, e.g. `https://dictionary.wadgaris.org`
   (Coolify may have filled in a generated one: replace it). Coolify's proxy handles HTTPS and
   forwards to port 80 of `web`. The `backend` service gets no domain.
3. Environment variables: none are needed. What can be changed:
   - `GARINA_ALLOWED_HOSTS` and `GARINA_CSRF_TRUSTED_ORIGINS` follow the domain of `web`. Set them
     only for several domains, e.g. `dictionary.wadgaris.org,www.dictionary.wadgaris.org` and
     `https://dictionary.wadgaris.org,https://www.dictionary.wadgaris.org`.
   - `SERVICE_BASE64_64_SECRETKEY` is Django's secret key, generated by Coolify on the first deploy
     and kept from then on. Changing it signs everyone out.
   - `GARINA_ENABLE_ADMIN=1` serves the Django admin at `/admin/`. Leave it at 0; turn it on only
     for a specific task, ideally with an address allowlist in Caddy.
   - `GARINA_HSTS_SECONDS` (30 days by default) and `GARINA_WIKTIONARY_CONTACT` (optional).
4. Deploy. Migrations run automatically on every start, after a backup of the database whenever
   there are new ones (`/data/backups/pre-migrate-*`, the last 5 kept).
5. In Coolify's terminal for the `backend` container, import the sheets and create your account.
   The import can read Google Sheets CSV export links directly
   (File → Share → Publish to web → CSV, or `…/export?format=csv&gid=…`):

   ```sh
   python manage.py import_sheets --classical "https://…" --neo "https://…" \
       --classical-derivations "https://…" --neo-derivations "https://…"
   python manage.py create_editor maria
   ```

Everything that must survive a redeploy is in the `garina-data` volume (`/data`): the SQLite
database, the secret key and the throttling cache.

#### Backups

The app runs SQLite in WAL mode, so don't copy `db.sqlite3` on its own while the app is running.
`manage.py backup_db` takes a consistent, checked copy at any time:

```sh
python manage.py backup_db --keep 14     # → /data/backups/db-<time>.sqlite3, keeping the 14 newest
```

1. **Nightly:** in Coolify, under the resource's *Scheduled Tasks*, add a task with that command,
   e.g. at `0 3 * * *`, and `backend` as the service (container) to run it in.
2. **Off the server:** copies in the volume don't survive losing the server or the volume. Copy
   `/data/backups` elsewhere regularly, encrypted (restic, borg or rclone from a cron job on the
   host). The copies contain the editors' two-factor secrets.
3. **Restore** (try it once before going live):
   1. stop the resource in Coolify;
   2. copy the backup over `/data/db.sqlite3` and delete `/data/db.sqlite3-wal` and `-shm` if present;
   3. start it again, then check `/api/health` and sign in.

`import_sheets --replace` also takes a backup first, and refuses to throw away work done in the app
unless told to with `--discard-app-edits`.

Request path: Coolify's Traefik (TLS) → `web` (Caddy: static files, security headers, passes the
real client IP) → `backend` (gunicorn + Django, admin static files via WhiteNoise).

## Importing the sheets

`import_sheets` reads the CSV exports from Google Sheets, either as files or as CSV export URLs: the
two word sheets and, optionally, the two derivation sheets. It imports rows in “#” order (classical
first), so entry numbers follow the order in which words were coined. To re-import from scratch, add
`--replace`. This deletes every entry, tag, label and revision first.

What the importer does:

- **Merging rows.** Rows with the same spelling become one entry with several parts of speech when
  their etymology is identical, or when one row's etymology is just the other word (alnas adj. → alnas
  pron.). Otherwise they stay separate homonyms.
  Where that went wrong, editors correct it with “⋯” on the word's page. *Split entry* makes a part of
  speech an entry of its own, either with a copy of the etymology, languages, roots and cognates, or
  derived from the original: its etymology is then just the headword, linked to the original. *Merge
  entry* adds the entry's parts of speech to a homonym: what both have is joined, links to the entry
  (etymologies, synonyms, notes, encyclopedia articles) lead to the homonym, and the entry is removed. A
  snapshot of it stays in the revisions.
- **Glosses.** Each line of *meinam* becomes a gloss with its emoji. A leading “(poetic, archaic)”
  becomes labels. A period word in it, “(neo)” or “(medieval)”, sets that gloss's period. Subject
  words such as “(cryptography)” become topic tags. Indented lines become sub-senses; indented lines
  in brackets become the previous gloss's note.
- **Neo sheet.** *laiqam* sets the period of the row's glosses. *new meaning* rows are attached to the
  existing word; glosses already present are skipped, and the neo etymology is kept as the new gloss's
  “sense origin”. *genai* categories become tags on the row's glosses. If a row mixes periods
  (arnilaubam: mediæval word, “(neo)” sense), its tags go on the later sense only.
- **Etymology links.** Oderian words in the etymology text are linked to their entries. A quoted
  meaning after a word, as in `talkā "collective effort"`, is used to pick the right homonym.
  A word's other forms are recognised too, unless another entry has that spelling as its headword.
  A link means the word is formed from that entry (it lists the word under its derived terms),
  unless the entry is only mentioned for comparison: after *cf.*, *cf*, *cp.*, *compare*, *see*,
  *see also*, *akin to*, *related to* or *contrast*, up to the next semicolon, bracket or line
  break (“grgas + -ān, cf. crgān”). Such links stay links in the text, under *Compare (cf.)* in the
  editor, where a link's menu switches it between that and *Built from*.
- **Dates.** *deinas* becomes the entry's coinage date. For new meanings it becomes the gloss's date.
- **Needs review.** Anything the importer had to guess is flagged with an explanation. Editors can tick
  “Needs review” in the lexicon toolbar to work through them.
- **Derivation sheets.** Each prefix or suffix becomes an entry of kind *affix*, listed on the
  “Derivation” sheet tab rather than in the word list. *role*, *inflexion* and *morph* describe the
  words the affix forms (-tis: feminine i-stem nouns). *usage* lines become glosses like *meinam*.
  *irregular* becomes the inflection notes, and each pair of *example* lines (“kenetei → kentis” /
  “to begin → beginning”) becomes an example. Further spellings in the *derivation* cell become
  “other forms”. When each line has its own role or gender (“-ēnas / -ēntis”), the lines become
  separate affixes. Values that don't fit, such as a stem on a prefix, are kept in the notes.
- **Affix links.** Affixes in word etymologies (“lītei + -tus”, “eti- + saqitei”) link to the
  affix, including its other forms and notation (-(i)kas matches -ikas and -kas). A linked entry's
  other forms become links in the text itself (“banus + -as” links -as to -nas). Each affix page
  lists the words formed with it. When several affixes share a spelling (-ān), the importer picks
  the best fit. An affix can't be newer than the word. After that it prefers a matching part of
  speech and gender, the same period, a shared topic, and an English suffix in the gloss
  (acetone ↔ “-one”). If affixes from the same sheet still tie, the first one in the sheet wins. A
  tie between the classical and neo sheets is flagged for review instead.
- **Borrowings.** An etymology clause (split at “;” and line breaks) that starts with a language
  becomes a link to that language. “romani ćhaj”, “AGk. κορίαννον”, “via japanese 豆腐” are
  borrowings; “calque latin scientia” and “partial calque lat uncia” are calques. The language has to
  be followed by a form, not “+”, so the Oderian *en* in “en + -dini” isn't read as English.
  Recognised names are the list in `backend/dictionary/borrowings.py` plus every language and
  merged name in the database. Names are stored as written (*agk*). On the **Languages** page
  (editors) you can rename them, give them other names and abbreviations (*fr* for *French*:
  words whose etymology already uses a newly added name are linked at once), merge them (*agk* →
  *Ancient Greek*) or ignore them (for example a
  proto-language words are inherited from). `--replace` keeps languages, so renames, merges and
  ignores survive re-imports.
  `manage.py detect_borrowings` adds links to existing entries without re-importing.
- **Cognates** are entered in the editor, as a tree: a cognate can sit under another (Welsh *afal*
  under Proto-Celtic *\*abūl*). Each links to Wiktionary: `Reconstruction:Proto-Celtic/abūl` for a
  form starting with `*` (or in a Proto- language), otherwise `afal#Welsh`. The language's
  *Wiktionary name* and whether links leave out length marks (Latin *mālum* → `malum`) are set on the
  Languages page; a cognate can also have its own link instead. Links open in a new tab with
  `rel="noopener noreferrer"`, like all links to other sites (also those in notes).
- **Synonyms** link entries both ways (shown on each other's pages, with the meaning they share), in
  one of two ways that readers see as one list:
  - *one by one*: A is a synonym of B, which says nothing about B's other synonyms;
  - in a *synonym group*, for words that all share one meaning: each is a synonym of all the others,
    and a word that joins gets them all. A word can be in several groups, one for each of its
    meanings, and these stay apart. A link that a group covers is dropped, and a group left with
    one word is deleted.

  In the editor, *+ Synonym* finds words and groups (listed first) by spelling or by meaning, and
  *Make a group…* turns words linked one by one into a group. *Leave group* takes out only the word
  being edited. *Find synonyms* joins the groups and links the words with the same meaning.
  *Move to see also* turns a group into one under “See also” (below), for every word in it.

  For the whole dictionary there is `manage.py link_synonyms` (`--dry-run` to see the result first):
  entries with a gloss that reads the same (ignoring case and spacing) are linked, except words
  spelled the same (homonyms) and a word with an affix. Three or more become a group, two a pair. It
  only adds, so a link removed by hand comes back if the glosses still match when it is run again.
  `--convert` links nothing new: it only makes groups of words that are all linked to each other
  already.
- **See also** has other words, linked exactly like synonyms (both ways, one by one or in groups), and
  links to encyclopedia articles and other sites. In the editor, the dropdown of *+ See also* says
  what to add: an *Entry* (or a group), a *Link* (an address, or the title of an article), or a page on
  the English *Wikipedia* or *Wiktionary* by its title, which is saved as an ordinary link. *Move to
  synonyms* turns a group into a synonym group. *Find synonyms* and `link_synonyms` leave out words
  linked here: an editor decided they are no synonyms (the epithets of a god, say).
- **Topics for many words at once**: *Add a topic to many words* (in the “⋯” menu of the Topics & labels page, for editors) takes a
  pasted list of headwords (one per line, up to 5000), shows what it matched (not found, matched
  ignoring accents, homonyms, words with several meanings), then adds the topic to every top-level
  meaning of those words, with a revision for each entry. It only adds; running it twice changes
  nothing. The same from a terminal: `manage.py tag_words name words.txt [--dry-run]`.
- **Link previews**: a link to a word shared in Discord, WhatsApp, Slack, iMessage, Mastodon
  and the like shows the word itself: its title, a description (meanings, grammar, period,
  origin), the period's colour (Discord's embed bar) and a preview card drawn by the server
  (headword, its Etruscan spelling, grammar, meanings, period, and the word's first picture).
  The other pages have their own too (`backend/dictionary/previews.py`): articles, works (with
  author, translator, type and status), authors, varieties, About and Grammar show their first words and
  first picture, or a drawn card with their title without one; the encyclopedia, Culture, their categories and
  the list of works say what is in them.
  Those apps don't run the page's scripts, so in production Caddy serves `page.html` (written
  by the build: `index.html` with its `<title>` and `<meta>` tags as a template) and fills the
  tags in from `/api/share/head…`; only what Caddy itself matched in the
  address (the number in `/entry/<number>`, an article's address …) goes into that request. Cards are cached and their link changes when the
  word does, so previews update. The card fonts (IBM Plex, Noto Sans Old Italic; SIL Open Font
  License) are in `backend/dictionary/fonts`. With the backend unreachable the page falls back
  to the general tags. The Vite dev server always shows the general ones.
  The same request decides the page's status: 404 for a word, article, work … that does not exist (the
  app still shows its message). Addresses the app does not have are 404 as well, so a new route in
  `frontend/src/router.js` has to be added to `frontend/Caddyfile` too. The Vite dev server always answers 200.
- **Pictures** illustrate meanings (henbane: the plant). They live in a **picture library**
  (Pictures page, editors), each with what is needed to credit it: title, description (the
  default caption), author, licence, licence link and source. **Import from Wikimedia Commons**
  by pasting a file page (or a Wikipedia picture's link): author, licence and source come from
  Commons' file data, the file is downloaded once at 1600 px and hosted here, so visitors never
  contact Wikimedia; files only on a Wikipedia (possibly non-free) are refused, and a file
  imported twice is the same library picture. Or upload (JPEG, PNG, WebP, GIF; at most 10 MB,
  big photos scaled down in the browser first) and fill in the credit. The server re-encodes
  every picture as WebP (at most 1600 px, plus a thumbnail), dropping metadata such as a phone
  photo's location. In the editor, “+ Picture” on an open meaning takes pictures from the library (or a
  new import or upload, or a dropped or pasted file), each with an optional caption of its own (captions take **bold** and *italics*, and a
  translation shown under them: “raudas **abāl**” / “red **apple**”);
  one picture can illustrate several meanings. The word page shows an entry's pictures together,
  floated beside the meanings (the first small, with caption and meaning number; the rest as
  tiny thumbnails); a click opens them large with their credit. The library shows where each
  picture is used, and finds unused ones and ones without a licence. **Replace file** there puts a corrected
  file in a picture's place everywhere it is used, keeping its title, captions and credit (the old file is deleted). Files live in `pictures/`
  beside the database (the data volume in Docker; `GARINA_PICTURES_DIR` to move them) and are
  not in the database backups: back up the volume, or that folder, to keep them.
- **Meanings, example sentences and citations**, and their translations, take **bold** and *italics*,
  e.g. to highlight the word: “raudas **abāl**” / “red **apple**”, or in a meaning to describe the
  word's grammar rather than translate it: “[+PST.PTC] *forms the past tense*” (searches ignore the marks). Ctrl+B and Ctrl+I mark the selection, or
  the word at the cursor. Anything else is shown as typed; `\*` is an asterisk
  (`frontend/src/lib/sentence.js`).
- **Recordings**: a headword, an example sentence and a citation's passage can each be spoken by an
  editor, and everyone can then listen to them (and download them: only record a voice whose owner
  agrees to that). “Record” is under each of them in the editor, at most 30 seconds. The browser cuts the silence at the ends,
  evens out the loudness and sends plain samples (`frontend/src/lib/audio.js`); the server
  accepts only a WAV file of exactly that shape, so it never runs an audio decoder on an upload, and
  keeps a 64 kbit/s mono MP3 of about 8 KB a second (`backend/dictionary/recordings.py`). Pages fetch a
  recording only when someone listens. A take belongs to the word or sentence once the entry is
  saved; replaced and removed ones are deleted then, takes never saved after a day (at the next upload). When the text
  changes after it was recorded, the editor says so. Splitting an entry shares the headword's
  recording between the two; merging keeps one. Files live in `recordings/` beside the database
  (`GARINA_RECORDINGS_DIR` to move them) and, like pictures, are not in the database backups.
  Browsers only allow the microphone over https or on localhost.
- **Inherited words** come from an *ancestor* language: Proto-Indo-European, known as *pie* (set on
  the Languages page). Their etymologies are written like borrowings, “pie *h₁n̥gʷnís”: the
  importer (and a one-off migration for existing entries) turns a bare PIE form (“swéḱruh₂”,
  recognised by its laryngeals, ʰ ʷ ḱ ǵ or syllabic r̥ l̥ m̥ n̥) into “pie *swéḱruh₂”, and the word is
  recorded as *inherited from* PIE: not a borrowing, its own kind of origin in the filters. Each
  form links to its Wiktionary reconstruction page once that is known to exist, also later forms
  in a chain (“pie *h̥₁gʷnis ← *h₁n̥gʷnís”).
- **Roots**: an inherited word can be filed under the PIE roots it comes from (*\*h₂wes-*), in the
  editor or many at once on the Roots page (editors), and the word list filters by root. Spellings
  differing only in stress accents are one root (an acute on a consonant, ḱ ǵ, is not stress);
  roots that share a form (*\*h₃ed-* ‘to bite’, ‘to smell’) are told apart by their meaning: in the
  editor, type the meaning after the form (“h₃ed- to smell”) to add the second one.
  *Find roots on Wiktionary* (in the “⋯” menu of the Roots page, or `manage.py fill_roots [--dry-run]`) reads the
  reconstruction page of each inherited word without a root, which usually names the root, in
  the background (about one request per 50 words, paced; an interrupted run keeps what it found).
- **Wiktionary words in etymologies**: a word after a language name (“calque latin *professor*”,
  “cf. lat. *alcohol*”, “pgmc *\*sīlą*”) links to its Wiktionary page, using the same page names as
  cognates. Many such pages do not exist, so a word only becomes a link once Wiktionary has been
  asked: 50 titles a request, checking that the page has a section for that language (a lower-case
  name is also looked for capitalised: *europa* → Europa). Checks happen in the background (one queue per
  server process, a request a second, never while a page waits) when an entry is saved, when a
  language's Wiktionary name changes, and while you type an etymology in the editor; answers are
  kept in `WiktionaryPage` (pages found missing are asked about again after 30 days). Cognates
  whose page is known to be missing are shown without a link. After an import, or to see coverage:

  ```sh
  manage.py check_wiktionary                 # check new pages (about 10 requests for the whole dictionary)
  manage.py check_wiktionary --dry-run       # report only, per language: linked / no page / unchecked
  manage.py check_wiktionary --list-missing  # also list the words without a page
  ```

  Common abbreviations from the sheets get Wiktionary's name for their language when created
  (agk → Ancient Greek, pgmc → Proto-Germanic, sl → Proto-Slavic …); the report points out
  languages whose words are never found, which usually means the Wiktionary name needs setting.
- The *rasnas* column is ignored. The Etruscan spelling is generated in the frontend
  (`frontend/src/lib/rasnas.js`).

## The encyclopedia

Articles about topics, at `/wiki` (the front page: number of articles, a random one, categories,
newest articles, recent activity) and `/wiki/<address>`. Editors of the dictionary are the editors
of the encyclopedia. (In the code and in addresses it is called wiki.)

- **Addresses** are made from the title: lower case, dashes, no length marks or other accents
  (*Wadgarinas Urdabāgs* → `/wiki/wadgarinas-urdabags`). A changed title keeps its address; an
  address can be changed in the editor, and the old one then leads to the new one.
- **Translation** (optional) is the title in English (*Flautsatīn*: Fluoxetine). It stands under the title and in
  lists, and search finds the article by it.
- **Wikipedia** (optional) is the page about the topic on the English Wikipedia, given as its title or a link to it
  (`backend/wiki/wikipedia.py`). A button at the top of the article leads there, for readers who do not understand Oderian well.
- **Text** is Markdown, with the table of contents made from its headings. HTML is shown as text,
  except `<sup>`, `<sub>` and `<br>`.
- **Subscript and superscript**: `H~2~O`, `SO~4~^2-^`, `x^2^`, also in headings, infoboxes and
  captions. No spaces between the marks (use `<sub>` or `<sup>` for that); `\~` and `\^` are the
  signs themselves. Search finds the formula without its marks, *H2O*.
- **Glosses**: in a quotation, a line that begins with `>:` is a gloss, with its abbreviations in small
  capitals. Each of its words stands under one of the line directly above it, if there is one:

  ```
  > welas esti gmān en mejami
  >: good-NOM.SG.M be-3SG.IND.PRS man-NOM.SG in market-DAT.SG
  > ‘The good man is in the market.’
  ```

  The *Gloss* tool adds a sample to write over. Several `>:` lines in a row stand under the same words. `&nbsp;` keeps two words in one column.
  Search finds the words of glosses; excerpts and link previews leave them out.
- **Links** to entries are ordinary links, `[bāgs](/entry/12)`. The editor writes them: type `[[`,
  press Ctrl+K or use the toolbar, and look for the word by spelling or meaning. The same popup
  links to other articles and web pages; with the cursor in a link, *Edit* changes it.
- **Pictures** come from the dictionary's picture library (or are added to it: toolbar, paste or
  drop): `![caption](picture:12)`, or `![caption](picture:12 "left")` / `"wide"` for another
  position. Without a caption, the library's own is shown. The library lists the articles that
  use a picture.
- **Infoboxes** stand at the right of the text (above it on phones). The *Infobox* tool opens a form
  with a preview: a heading (the article's title unless another is given), labels with values,
  subheadings, pictures as wide as the box or up to four side by side, and text. In the Markdown:

  ```
  :::infobox Urdia
  ![The harbour](picture:3)
  ![Arms](picture:4) ![Flag](picture:5)
  ## Geography
  Capital: [bāgs](/entry/12)
  Languages: Oderian
    Latin
  A line without a label is text across the box.
  :::
  ```

- **Tables** can have merged cells and headings anywhere (`frontend/src/lib/table.js`). The *Table* tool
  opens a form to fill in, or, with the cursor in a table, that table (`TableEditor.vue`): Tab, Enter
  and the arrow keys go from cell to cell; Shift+arrows, Shift+click or dragging choose several, to
  join, make headings, copy or clear. Cells copied from a spreadsheet can be pasted. In the Markdown, a cell with
  only `<` is part of the cell to its left, one with only `^` part of the cell above, and a cell all
  in **bold** is a heading, of its row or its columns. Rows of headings below the first belong to the
  table's head; a first row left empty is not shown. `\<` and `\^` are the signs themselves.

  ```
  |          | Singular | <      | Plural | <      |
  | -------- | -------- | ------ | ------ | ------ |
  | **Case** | **m.**   | **f.** | **m.** | **f.** |
  | **nom.** | one      | two    | both   | <      |
  | **acc.** | ^        | three  | four   | five   |
  ```

- **Categories** are the dictionary's topics (Topics & labels page).
- **From entries**: “See also” in the entry editor takes articles (under *Link*) as well as words and links to other sites;
  the article lists those entries under “In the dictionary”.
- **Thumbnails**: the first picture in the text (`Article.thumbnail`, worked out on every save) stands beside the article in
  lists, and beside its start on the page of an author it is about.
- **Link previews** show the article's first paragraph and first picture.
- Every save and deletion is kept in `ArticleRevision`. Visitors see recent activity without names
  or deletions. Articles are in the database, so its backups include them.
- `import_sheets --replace` gives entries and topics new numbers, which would break the articles'
  links and categories: with articles in the encyclopedia it refuses without `--discard-app-edits`.

### Looking up words

Selecting a single word in the text of an encyclopedia article or a work shows a button, *Look up*, which opens a small popup
with that word in the dictionary (`WordLookup.vue`). Only the Oderian text has it: not prefaces, translations of captions,
code, PDFs or Culture. What counts as a word is in `frontend/src/lib/lookup.js`. Unlike the search, it finds only words spelled exactly
so, long vowels included, or with a form that is (`/api/words/exact`); if there are none, it links to the dictionary's own search.

## Culture

Articles in English on the culture of the Oderians, at `/culture`. They work like the encyclopedia's, with the same
Markdown, pictures, topics as categories, “See also” links from entries, history and link previews, but have no
translation or Wikipedia page.

- An `Article` belongs to one `Section`, `wiki` or `culture`, which is also its address on the site and in the API
  (`/api/culture/articles` …). Both have the same routes (`backend/wiki/api.py`, `frontend/src/router.js`) and views
  (`frontend/src/views/Wiki….vue`); what differs is in `frontend/src/lib/sections.js`.
- Addresses, front page, search, categories and recent activity are each section's own: `/wiki/weles` and
  `/culture/weles` can both exist. An article cannot be moved to the other section.
- When editors look for an article to link to, they find those of both.
- The MCP server does not search Culture; an entry's “See also” gives such an article's address.

## Pages and works

**About** (`/about`) and **Grammar** (`/grammar`) are long texts that editors change with the *Edit* button
on them, in the encyclopedia's Markdown. Their contents, made from the headings, stand beside the text and mark the
section being read. Below its text, About shows the dictionary in figures (`DictionaryFigures.vue`).

**Works** (`/works`) are translations into Oderian or original works, finished or in progress. The media type
(Poem, Literature, Academic article …) can be any name: a new one appears among the filters as soon as a
work has it, and goes with the last. A work has a text in Markdown, a PDF, or both. Its **preface**, also
Markdown, is for what is said *about* it (background, notes on the translation): it is shown before the work,
set apart from it.

**Authors** (`/authors`) are those who wrote or translated works: a work's author and translator are both links to an
`Author`, so someone who does both has one page, with a text in Markdown and all their works. In a work's form
they are entered by name: a new name makes an author when the work is saved. No two authors have the same name
(capitals aside), a change of name shows on all their works, and an author can only be deleted once no work names them.
Instead of a text of their own, an author can have an article on Culture (figures of Oderian history, say): their page
then shows the start of that article with a link to the rest, above their works. It is one or the other: choosing an
article in the author's editor removes the introduction and text written there.

PDFs:

- at most 25 MB, kept as uploaded in `documents/` beside the database (`GARINA_DOCUMENTS_DIR` to move
  them). Like the pictures they are **not** in the database backups: back up the volume, or that folder;
- replacing one (say with a newer draft) or deleting its work deletes the file. The work's address
  stays the same, the file's own does not: link to the work;
- read in the page with the site's own reader (`PdfReader.vue`, on Mozilla's PDF.js): one page at a time, or
  two like an open book on wide screens; ← → or swiping turn the pages, the PDF's own outline is its
  contents, and `/works/<address>?page=12` leads to a page. Only the parts of the file that are being read
  are fetched. PDF.js is loaded with the first PDF; the odd files it needs for some PDFs are at `/pdfjs/`.

About and Grammar are empty until an editor writes them: no migration adds any text. Every save and deletion
is kept in `TextRevision` (the texts, not the PDFs). Addresses of the project's former site, wadgaris.org
(`/history`, `/language`, `/glates`, `/a-christmas-carol` …), lead to where their texts belong here (see
`frontend/src/router.js`).

## Editors and two-factor sign-in

Accounts are created only on the server:

```sh
uv run python manage.py create_editor maria          # add --admin for Django admin access
uv run python manage.py setup_2fa maria              # replace a lost authenticator, new backup codes
uv run python manage.py create_editor jonas --email jonas@example.org   # codes by email instead
uv run python manage.py setup_2fa jonas --email jonas@example.org       # switch an account to email
uv run python manage.py changepassword maria
```

Editors see who changed what, by the display name each can choose under Account in the app; until then it says
“an editor”. Usernames are never sent to anyone but their owner.

`create_editor` shows a QR code for any TOTP app (Aegis, 2FAS, Google Authenticator…), checks a code,
then prints ten one-time backup codes.

Signing in is two steps. After the password, the session only remembers a “pending” user for five
minutes. The user is logged in only after a valid authenticator, email or backup code. All write endpoints require a
verified second factor and a CSRF token. Failed attempts are throttled for 15 minutes: 5 for an
account from one address, 50 for an account from anywhere (so nobody can lock an editor out from
elsewhere), and 20 per address. Failed sign-ins and lockouts are logged. The Django admin at
`/admin/` (development only, or with `GARINA_ENABLE_ADMIN=1`) also requires the second factor.

Editors stay signed in for three days after they last used the site.

In the app, sign-in sits behind the small lock icon at the top right.

### Sign-in codes by email

For an editor without an authenticator app, `--email` makes the second step a code sent to them. An
account uses one method at a time: setting up either one replaces the other and the backup codes. Both
commands first send a code to the address and ask for it.

This is weaker than an authenticator app, because whoever can read the mailbox can read the codes. The
editor should have two-factor sign-in on the mailbox itself, and a different password there. For the
same reason, never add password resets by email. The address can only be changed on the server.

Codes are sent only after a correct password, at most once a minute per account. They work once, for five
minutes. If the email can't be sent, the editor can still use a backup code, and the error is logged.

It needs a mail server that speaks SMTP with STARTTLS. With Amazon SES:

1. Verify the sending domain (with DKIM). While the SES account is in the sandbox, verify each editor's
   address too.
2. Create SMTP credentials in the same region (they are not ordinary AWS access keys), and limit their
   IAM user to `ses:SendRawEmail` with a condition on `ses:FromAddress`.
3. Set these variables (in Coolify, under Environment Variables) and redeploy:

| variable | |
|---|---|
| `GARINA_EMAIL_HOST` | e.g. `email-smtp.eu-central-1.amazonaws.com` |
| `GARINA_EMAIL_PORT` | default `587` |
| `GARINA_EMAIL_USER`, `GARINA_EMAIL_PASSWORD` | the SMTP credentials |
| `GARINA_EMAIL_FROM` | the sender, e.g. `noreply@example.org` |

In development, without `GARINA_EMAIL_HOST`, emails are printed in the backend's console.

### Turning two-factor sign-in off for local development

`GARINA_REQUIRE_2FA` controls the second step. It defaults to on, separately from `GARINA_DEBUG`.

- The Docker development stack sets it to `0` (see `.env`), so a password is enough locally and
  any account works, including one made with `createsuperuser`. Set `GARINA_REQUIRE_2FA=1` in
  `.env` to try the real flow.
- `docker-compose.yml`, which Coolify deploys, pins it to `1`.
- When it is off, `manage.py check` and every server start print the warning `garina.W001`.
- Outside Docker, run `GARINA_DEBUG=1 GARINA_REQUIRE_2FA=0 uv run python manage.py runserver`.

## Production without Docker

Environment variables:

| variable | |
|---|---|
| `GARINA_SECRET_KEY` | required, a long random string |
| `GARINA_ALLOWED_HOSTS` | e.g. `dictionary.wadgaris.org` |
| `GARINA_CSRF_TRUSTED_ORIGINS` | e.g. `https://dictionary.wadgaris.org` |
| `GARINA_BEHIND_PROXY=1` | trust `X-Forwarded-Proto`/`-For` from your reverse proxy |
| `GARINA_DB_PATH` | SQLite file (default `backend/db.sqlite3`) |
| `GARINA_STATIC_ROOT`, `GARINA_CACHE_DIR`, `GARINA_PICTURES_DIR`, `GARINA_DOCUMENTS_DIR` | optional paths |
| `GARINA_REQUIRE_2FA` | leave unset (on); `0` only for local development |
| `GARINA_EMAIL_*` | optional, for [sign-in codes by email](#sign-in-codes-by-email) |
| `GARINA_WIKTIONARY_ONLINE` | `0` stops all requests to Wiktionary (default on; always off in tests) |
| `GARINA_WIKTIONARY_CONTACT` | optional address or URL added to the requests' generic user agent |
| `GARINA_ENABLE_ADMIN=1` | serve the Django admin in production (off by default; keep it behind an allowlist) |

```sh
cd frontend && pnpm install --frozen-lockfile && pnpm build   # → frontend/dist
cd backend && uv run python manage.py migrate && uv run python manage.py collectstatic
uv run gunicorn config.wsgi --bind 127.0.0.1:8000 --workers 3 --worker-class gthread --threads 8
```

Give the reverse proxy the same request body limit, body buffering, timeouts and security headers
(Content-Security-Policy and the rest) as `frontend/Caddyfile`.

Example Caddyfile:

```
dictionary.wadgaris.org {
    encode zstd gzip
    handle /api/* { reverse_proxy 127.0.0.1:8000 }
    handle_path /static/* { root * /srv/garina/backend/staticfiles; file_server }
    handle {
        root * /srv/garina/frontend/dist
        try_files {path} /index.html
        file_server
    }
}
```

Back up the SQLite file regularly. Every save also stores a JSON snapshot of the entry in the
`Revision` table, which you can view in the Django admin.
