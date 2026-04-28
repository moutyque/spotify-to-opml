# Spotify → OPML Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a small Python CLI that authenticates to Spotify, fetches the user's followed podcasts, resolves their public RSS feeds via Podcast Index, and emits an OPML 2.0 file ready to import into AntennaPod.

**Architecture:** Three pure-ish modules with plain-data interfaces — `spotify` (OAuth + show fetcher), `resolver` (Podcast Index lookup + confidence scoring), `opml` (OPML 2.0 emitter) — wired together by a thin `cli` orchestrator. Pure functions (scoring, OPML serialization) get full unit tests; HTTP integrations are tested with mocked responses.

**Tech Stack:** Python 3.11+, `spotipy` (Spotify OAuth + API), `requests` (Podcast Index HTTP), `python-dotenv` (config), `pytest` + `responses` (testing). Dependency management with `uv`.

**Spec:** `docs/superpowers/specs/2026-04-28-spotify-to-opml-migration-design.md`

---

## File Structure

```
spotify-to-opml/
├── .env.example                      # Documents required secrets
├── .gitignore                        # Already exists
├── README.md                         # Setup + run instructions
├── pyproject.toml                    # Deps + script entry point
├── spotify_to_opml/
│   ├── __init__.py                   # (empty)
│   ├── __main__.py                   # `python -m spotify_to_opml` entry
│   ├── opml.py                       # OPML writer (Unit 3)
│   ├── resolver.py                   # Podcast Index resolver + scoring (Unit 2)
│   ├── spotify.py                    # Spotify OAuth + show fetcher (Unit 1)
│   └── cli.py                        # main() orchestration
└── tests/
    ├── __init__.py                   # (empty)
    ├── test_opml.py                  # OPML serialization tests
    ├── test_resolver.py              # Scoring + classification + HTTP tests
    └── test_spotify.py               # Pagination + extraction tests
```

Note on layout: the spec described "a single Python script" loosely — splitting along the three-unit boundary it defined makes each unit testable in isolation and matches the explicit "plain-data interfaces" guidance. Each file is small and focused.

---

## Task 1: Project bootstrap

**Files:**
- Create: `pyproject.toml`
- Create: `.env.example`
- Create: `README.md`
- Create: `spotify_to_opml/__init__.py`
- Create: `tests/__init__.py`

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "spotify-to-opml"
version = "0.1.0"
description = "Export Spotify podcast subscriptions to OPML"
requires-python = ">=3.11"
dependencies = [
    "spotipy>=2.23.0",
    "requests>=2.31.0",
    "python-dotenv>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "responses>=0.25.0",
]

[project.scripts]
spotify-to-opml = "spotify_to_opml.cli:main"

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
include = ["spotify_to_opml*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Create `.env.example`**

```env
# Spotify Developer app — https://developer.spotify.com/dashboard
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback

# Podcast Index API — https://api.podcastindex.org/signup
PODCASTINDEX_API_KEY=
PODCASTINDEX_API_SECRET=
```

- [ ] **Step 3: Create `README.md`**

````markdown
# spotify-to-opml

Export your Spotify podcast subscriptions to an OPML 2.0 file for import into AntennaPod, gPodder, Podcast Addict, or any open-source podcast app.

## Setup

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
cp .env.example .env
# Fill in .env with your Spotify and Podcast Index credentials
```

### Get credentials

1. **Spotify** — create an app at <https://developer.spotify.com/dashboard>, copy Client ID/Secret, register redirect URI `http://127.0.0.1:8888/callback`.
2. **Podcast Index** — sign up at <https://api.podcastindex.org/signup>, copy API key/secret.

## Run

```bash
python -m spotify_to_opml
```

A browser window opens for Spotify OAuth. After authorization, the script writes:

- `subscriptions.opml` — feeds with confident matches, ready to import.
- `review.txt` — low-confidence matches (still in the OPML — review and remove if wrong).
- `unmatched.txt` — shows for which no RSS feed was found.

## Import into AntennaPod

1. Install AntennaPod (F-Droid recommended).
2. Settings → Synchronization → gpodder.net → log in.
3. Settings → Import/Export → Import OPML → select `subscriptions.opml`.

## Tests

```bash
pytest
```
````

- [ ] **Step 4: Create empty package files**

```bash
touch spotify_to_opml/__init__.py tests/__init__.py
```

- [ ] **Step 5: Set up venv and verify install**

Run:
```bash
cd /Users/qmouty/IdeaProjects/spotify-to-opml
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
pytest --co
```

Expected: install succeeds, `pytest --co` reports "no tests collected" (no errors).

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml .env.example README.md spotify_to_opml/__init__.py tests/__init__.py
git commit -m "chore: bootstrap project (pyproject, env example, readme, package skeleton)"
```

---

## Task 2: OPML writer

**Files:**
- Create: `spotify_to_opml/opml.py`
- Create: `tests/test_opml.py`

Pure functions. TDD'd in full because the OPML output is the script's primary deliverable.

- [ ] **Step 1: Write failing tests**

Create `tests/test_opml.py`:

```python
from spotify_to_opml.opml import build_opml_document


def test_empty_feed_list_produces_valid_opml():
    xml = build_opml_document([])
    assert '<?xml version="1.0" encoding="UTF-8"?>' in xml
    assert '<opml version="2.0">' in xml
    assert "<body>" in xml and "</body>" in xml
    assert "<outline" not in xml


def test_single_feed_produces_outline_element():
    feeds = [{"name": "Darknet Diaries", "feedUrl": "https://feeds.example.com/darknet"}]
    xml = build_opml_document(feeds)
    assert '<outline type="rss"' in xml
    assert 'text="Darknet Diaries"' in xml
    assert 'title="Darknet Diaries"' in xml
    assert 'xmlUrl="https://feeds.example.com/darknet"' in xml


def test_special_chars_in_title_are_escaped():
    feeds = [{"name": 'Q&A: "Tech" <Today>', "feedUrl": "https://x.example/feed"}]
    xml = build_opml_document(feeds)
    assert "&amp;" in xml
    assert "&quot;" in xml
    assert "&lt;" in xml and "&gt;" in xml
    assert "<Today>" not in xml.replace("<outline", "")  # raw < not in attrs


def test_special_chars_in_url_are_escaped():
    feeds = [{"name": "X", "feedUrl": "https://x.example/feed?a=1&b=2"}]
    xml = build_opml_document(feeds)
    assert "&amp;b=2" in xml


def test_multiple_feeds_preserve_order():
    feeds = [
        {"name": "First", "feedUrl": "https://1.example/feed"},
        {"name": "Second", "feedUrl": "https://2.example/feed"},
    ]
    xml = build_opml_document(feeds)
    assert xml.index("First") < xml.index("Second")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_opml.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'spotify_to_opml.opml'`.

- [ ] **Step 3: Implement `opml.py`**

Create `spotify_to_opml/opml.py`:

```python
"""OPML 2.0 emitter for podcast subscription lists."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import quoteattr


def build_opml_document(feeds: list[dict]) -> str:
    """Build an OPML 2.0 document from a list of {name, feedUrl} dicts."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head>",
        "    <title>Podcast subscriptions exported from Spotify</title>",
        "  </head>",
        "  <body>",
    ]
    for feed in feeds:
        name = quoteattr(feed["name"])
        url = quoteattr(feed["feedUrl"])
        lines.append(f'    <outline type="rss" text={name} title={name} xmlUrl={url} />')
    lines.append("  </body>")
    lines.append("</opml>")
    return "\n".join(lines) + "\n"


def write_opml(feeds: list[dict], path: Path) -> None:
    """Write OPML to disk."""
    path.write_text(build_opml_document(feeds), encoding="utf-8")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_opml.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add spotify_to_opml/opml.py tests/test_opml.py
git commit -m "feat(opml): add OPML 2.0 emitter for feed lists"
```

---

## Task 3: Scoring functions

**Files:**
- Create: `spotify_to_opml/resolver.py` (scoring section)
- Create: `tests/test_resolver.py`

Pure functions for the confidence scoring described in the spec. TDD'd because the score thresholds determine whether a show ends up in OPML, in review, or unmatched.

- [ ] **Step 1: Write failing tests**

Create `tests/test_resolver.py`:

```python
from spotify_to_opml.resolver import jaccard_similarity, score_candidate


# --- jaccard_similarity ---

def test_jaccard_identical_sets_returns_one():
    assert jaccard_similarity("Darknet Diaries", "Darknet Diaries") == 1.0


def test_jaccard_disjoint_sets_returns_zero():
    assert jaccard_similarity("alpha bravo", "charlie delta") == 0.0


def test_jaccard_is_case_insensitive():
    assert jaccard_similarity("Darknet Diaries", "darknet diaries") == 1.0


def test_jaccard_partial_overlap():
    # tokens: {a, b, c} vs {b, c, d} → intersection 2, union 4 → 0.5
    assert jaccard_similarity("a b c", "b c d") == 0.5


# --- score_candidate ---

def _candidate(title="", author="", dead=0):
    return {"title": title, "author": author, "dead": dead}


def test_exact_title_plus_author_match_scores_at_least_5():
    score = score_candidate(
        spotify_name="Darknet Diaries",
        spotify_publisher="Jack Rhysider",
        candidate=_candidate(title="Darknet Diaries", author="Jack Rhysider", dead=0),
    )
    assert score >= 5


def test_exact_title_alone_scores_4():
    # +3 exact title, +1 live = 4
    score = score_candidate(
        spotify_name="Darknet Diaries",
        spotify_publisher="Jack Rhysider",
        candidate=_candidate(title="Darknet Diaries", author="Some Other Person", dead=0),
    )
    assert score == 4


def test_fuzzy_title_with_author_match_scores_at_least_5():
    # +2 fuzzy + 2 author + 1 live = 5
    score = score_candidate(
        spotify_name="Darknet Diaries",
        spotify_publisher="Jack Rhysider",
        candidate=_candidate(title="Darknet Diaries Podcast", author="Jack Rhysider", dead=0),
    )
    assert score >= 5


def test_fuzzy_title_alone_scores_3():
    # +2 fuzzy + 1 live = 3
    score = score_candidate(
        spotify_name="Darknet Diaries",
        spotify_publisher="Jack Rhysider",
        candidate=_candidate(title="Darknet Diaries Podcast", author="Unrelated", dead=0),
    )
    assert score == 3


def test_dead_feed_loses_live_bonus():
    # +3 exact + 2 author + 0 live = 5 → still kept, but 1 lower than alive
    alive = score_candidate(
        spotify_name="X", spotify_publisher="Y",
        candidate=_candidate(title="X", author="Y", dead=0),
    )
    dead = score_candidate(
        spotify_name="X", spotify_publisher="Y",
        candidate=_candidate(title="X", author="Y", dead=1),
    )
    assert alive == dead + 1


def test_no_match_scores_at_most_1():
    score = score_candidate(
        spotify_name="Darknet Diaries",
        spotify_publisher="Jack Rhysider",
        candidate=_candidate(title="Some Cooking Show", author="A Chef", dead=0),
    )
    assert score <= 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_resolver.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement scoring**

Create `spotify_to_opml/resolver.py`:

```python
"""Podcast Index resolver: maps Spotify shows to RSS feed URLs with confidence scoring."""
from __future__ import annotations

import re


_TOKEN_RE = re.compile(r"\w+")


def _tokenize(s: str) -> set[str]:
    return set(t.lower() for t in _TOKEN_RE.findall(s))


def jaccard_similarity(a: str, b: str) -> float:
    """Token-set Jaccard similarity, case-insensitive."""
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def score_candidate(
    *,
    spotify_name: str,
    spotify_publisher: str,
    candidate: dict,
) -> int:
    """Score a Podcast Index candidate against the Spotify show.

    Scoring (cumulative):
      +3 exact title match (case-insensitive)
      +2 fuzzy title match (Jaccard >= 0.7)  — only if not exact
      +2 author/publisher match (case-insensitive substring, either direction)
      +1 feed is live (dead == 0)
    """
    title = (candidate.get("title") or "").strip()
    author = (candidate.get("author") or "").strip()
    dead = int(candidate.get("dead", 0) or 0)

    score = 0

    if title.lower() == spotify_name.lower():
        score += 3
    elif jaccard_similarity(title, spotify_name) >= 0.7:
        score += 2

    if author and spotify_publisher:
        a_lo, p_lo = author.lower(), spotify_publisher.lower()
        if a_lo in p_lo or p_lo in a_lo:
            score += 2

    if dead == 0:
        score += 1

    return score
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_resolver.py -v`
Expected: 9 passed.

- [ ] **Step 5: Commit**

```bash
git add spotify_to_opml/resolver.py tests/test_resolver.py
git commit -m "feat(resolver): add Jaccard + candidate scoring for RSS resolution"
```

---

## Task 4: Classification (matched / review / unmatched)

**Files:**
- Modify: `spotify_to_opml/resolver.py` — add `classify_show`
- Modify: `tests/test_resolver.py` — append classification tests

- [ ] **Step 1: Append failing tests to `tests/test_resolver.py`**

```python
from spotify_to_opml.resolver import classify_show


def test_classify_returns_matched_for_high_score():
    show = {"name": "Darknet Diaries", "publisher": "Jack Rhysider", "spotify_url": "https://x"}
    candidates = [
        {"title": "Darknet Diaries", "author": "Jack Rhysider", "dead": 0,
         "url": "https://feeds.example/dd"},
    ]
    result = classify_show(show, candidates)
    assert result["bucket"] == "matched"
    assert result["feedUrl"] == "https://feeds.example/dd"


def test_classify_returns_review_for_medium_score():
    show = {"name": "Darknet Diaries", "publisher": "Jack Rhysider", "spotify_url": "https://x"}
    candidates = [
        {"title": "Darknet Diaries Extra", "author": "Unrelated", "dead": 0,
         "url": "https://feeds.example/dd-extra"},
    ]
    result = classify_show(show, candidates)
    assert result["bucket"] == "review"
    assert result["feedUrl"] == "https://feeds.example/dd-extra"


def test_classify_returns_unmatched_for_low_score():
    show = {"name": "Darknet Diaries", "publisher": "Jack Rhysider", "spotify_url": "https://x"}
    candidates = [
        {"title": "Cooking Today", "author": "A Chef", "dead": 0,
         "url": "https://feeds.example/cooking"},
    ]
    result = classify_show(show, candidates)
    assert result["bucket"] == "unmatched"
    assert result.get("feedUrl") is None


def test_classify_picks_highest_scoring_candidate():
    show = {"name": "Darknet Diaries", "publisher": "Jack Rhysider", "spotify_url": "https://x"}
    candidates = [
        {"title": "Cooking", "author": "X", "dead": 0, "url": "https://wrong"},
        {"title": "Darknet Diaries", "author": "Jack Rhysider", "dead": 0, "url": "https://right"},
    ]
    result = classify_show(show, candidates)
    assert result["feedUrl"] == "https://right"


def test_classify_empty_candidates_is_unmatched():
    show = {"name": "X", "publisher": "Y", "spotify_url": "https://x"}
    result = classify_show(show, [])
    assert result["bucket"] == "unmatched"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_resolver.py -v -k classify`
Expected: FAIL with `ImportError: cannot import name 'classify_show'`.

- [ ] **Step 3: Append `classify_show` to `spotify_to_opml/resolver.py`**

```python
MATCHED_THRESHOLD = 5
REVIEW_THRESHOLD = 3


def classify_show(show: dict, candidates: list[dict]) -> dict:
    """Pick the best candidate and bucket the show as matched/review/unmatched.

    Returns: {bucket, feedUrl?, score?, name, publisher, spotify_url}
    """
    base = {
        "name": show["name"],
        "publisher": show.get("publisher", ""),
        "spotify_url": show.get("spotify_url", ""),
    }

    if not candidates:
        return {**base, "bucket": "unmatched", "feedUrl": None, "score": 0}

    scored = [
        (score_candidate(spotify_name=show["name"],
                         spotify_publisher=show.get("publisher", ""),
                         candidate=c),
         c)
        for c in candidates
    ]
    scored.sort(key=lambda x: x[0], reverse=True)
    top_score, top = scored[0]

    if top_score >= MATCHED_THRESHOLD:
        bucket = "matched"
    elif top_score >= REVIEW_THRESHOLD:
        bucket = "review"
    else:
        bucket = "unmatched"

    return {
        **base,
        "bucket": bucket,
        "feedUrl": top.get("url") if bucket != "unmatched" else None,
        "score": top_score,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_resolver.py -v`
Expected: 14 passed (9 prior + 5 new).

- [ ] **Step 5: Commit**

```bash
git add spotify_to_opml/resolver.py tests/test_resolver.py
git commit -m "feat(resolver): bucket candidates into matched/review/unmatched"
```

---

## Task 5: Podcast Index HTTP client

**Files:**
- Modify: `spotify_to_opml/resolver.py` — add `PodcastIndexClient`
- Modify: `tests/test_resolver.py` — append HTTP tests

The Podcast Index API requires HMAC-style signed headers. We test the request signing and response parsing with mocked HTTP using the `responses` library.

- [ ] **Step 1: Append failing tests to `tests/test_resolver.py`**

```python
import hashlib

import responses

from spotify_to_opml.resolver import PodcastIndexClient


@responses.activate
def test_search_byterm_sends_signed_headers():
    responses.add(
        responses.GET,
        "https://api.podcastindex.org/api/1.0/search/byterm",
        json={"feeds": []},
        status=200,
    )
    client = PodcastIndexClient(api_key="key123", api_secret="secret456")
    client.search_byterm("Darknet Diaries")

    req = responses.calls[0].request
    assert req.headers["X-Auth-Key"] == "key123"
    assert "X-Auth-Date" in req.headers
    assert "Authorization" in req.headers
    # Authorization is sha1(key + secret + date)
    expected = hashlib.sha1(
        ("key123" + "secret456" + req.headers["X-Auth-Date"]).encode()
    ).hexdigest()
    assert req.headers["Authorization"] == expected
    assert req.headers["User-Agent"]  # required, non-empty


@responses.activate
def test_search_byterm_returns_feeds_list():
    responses.add(
        responses.GET,
        "https://api.podcastindex.org/api/1.0/search/byterm",
        json={
            "feeds": [
                {"title": "Darknet Diaries", "author": "Jack Rhysider",
                 "url": "https://feeds.example/dd", "dead": 0},
            ]
        },
        status=200,
    )
    client = PodcastIndexClient(api_key="k", api_secret="s")
    feeds = client.search_byterm("Darknet Diaries")
    assert len(feeds) == 1
    assert feeds[0]["url"] == "https://feeds.example/dd"


@responses.activate
def test_search_byterm_returns_empty_list_on_no_results():
    responses.add(
        responses.GET,
        "https://api.podcastindex.org/api/1.0/search/byterm",
        json={"feeds": []},
        status=200,
    )
    client = PodcastIndexClient(api_key="k", api_secret="s")
    assert client.search_byterm("Nonexistent Show") == []


@responses.activate
def test_search_byterm_passes_query_param():
    responses.add(
        responses.GET,
        "https://api.podcastindex.org/api/1.0/search/byterm",
        json={"feeds": []},
        status=200,
    )
    client = PodcastIndexClient(api_key="k", api_secret="s")
    client.search_byterm("Darknet Diaries")
    assert "q=Darknet+Diaries" in responses.calls[0].request.url \
        or "q=Darknet%20Diaries" in responses.calls[0].request.url
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_resolver.py -v -k podcastindex or search_byterm`
Expected: FAIL with `ImportError: cannot import name 'PodcastIndexClient'`.

- [ ] **Step 3: Append `PodcastIndexClient` to `spotify_to_opml/resolver.py`**

```python
import hashlib
import time
from typing import Any

import requests


PODCAST_INDEX_BASE = "https://api.podcastindex.org/api/1.0"
USER_AGENT = "spotify-to-opml/0.1 (+https://github.com/qmouty/spotify-to-opml)"


class PodcastIndexClient:
    def __init__(self, api_key: str, api_secret: str, *, timeout: float = 15.0) -> None:
        self._key = api_key
        self._secret = api_secret
        self._timeout = timeout
        self._session = requests.Session()

    def _signed_headers(self) -> dict[str, str]:
        date = str(int(time.time()))
        signature = hashlib.sha1((self._key + self._secret + date).encode()).hexdigest()
        return {
            "X-Auth-Key": self._key,
            "X-Auth-Date": date,
            "Authorization": signature,
            "User-Agent": USER_AGENT,
        }

    def search_byterm(self, term: str) -> list[dict[str, Any]]:
        """Search for podcasts by term; returns list of feed dicts (may be empty)."""
        resp = self._session.get(
            f"{PODCAST_INDEX_BASE}/search/byterm",
            params={"q": term},
            headers=self._signed_headers(),
            timeout=self._timeout,
        )
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "5"))
            time.sleep(retry_after)
            resp = self._session.get(
                f"{PODCAST_INDEX_BASE}/search/byterm",
                params={"q": term},
                headers=self._signed_headers(),
                timeout=self._timeout,
            )
        resp.raise_for_status()
        return resp.json().get("feeds", []) or []
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_resolver.py -v`
Expected: 18 passed.

- [ ] **Step 5: Commit**

```bash
git add spotify_to_opml/resolver.py tests/test_resolver.py
git commit -m "feat(resolver): add Podcast Index HTTP client with signed requests"
```

---

## Task 6: Spotify show fetcher

**Files:**
- Create: `spotify_to_opml/spotify.py`
- Create: `tests/test_spotify.py`

`spotipy` handles OAuth and API calls. We wrap it to (a) yield normalized show dicts and (b) make pagination testable. Testing focuses on the extraction/pagination logic, not spotipy itself.

- [ ] **Step 1: Write failing tests**

Create `tests/test_spotify.py`:

```python
from unittest.mock import MagicMock

from spotify_to_opml.spotify import fetch_followed_shows


def _make_show_item(name: str, publisher: str, show_id: str) -> dict:
    return {
        "show": {
            "name": name,
            "publisher": publisher,
            "description": f"Description of {name}",
            "external_urls": {"spotify": f"https://open.spotify.com/show/{show_id}"},
        }
    }


def test_fetches_single_page():
    sp = MagicMock()
    sp.current_user_saved_shows.return_value = {
        "items": [_make_show_item("Darknet Diaries", "Jack Rhysider", "abc123")],
        "next": None,
    }
    shows = list(fetch_followed_shows(sp))
    assert len(shows) == 1
    assert shows[0]["name"] == "Darknet Diaries"
    assert shows[0]["publisher"] == "Jack Rhysider"
    assert shows[0]["spotify_url"] == "https://open.spotify.com/show/abc123"


def test_paginates_until_next_is_none():
    sp = MagicMock()
    page1 = {
        "items": [_make_show_item("A", "P1", "id1")],
        "next": "https://api.spotify.com/v1/me/shows?offset=1&limit=1",
    }
    page2 = {
        "items": [_make_show_item("B", "P2", "id2")],
        "next": None,
    }
    sp.current_user_saved_shows.return_value = page1
    sp.next.return_value = page2

    shows = list(fetch_followed_shows(sp))
    assert [s["name"] for s in shows] == ["A", "B"]
    sp.current_user_saved_shows.assert_called_once()
    sp.next.assert_called_once_with(page1)


def test_handles_empty_account():
    sp = MagicMock()
    sp.current_user_saved_shows.return_value = {"items": [], "next": None}
    assert list(fetch_followed_shows(sp)) == []


def test_skips_items_with_missing_show_field():
    # Spotify occasionally returns null shows for podcasts no longer available.
    sp = MagicMock()
    sp.current_user_saved_shows.return_value = {
        "items": [
            {"show": None},
            _make_show_item("Valid", "Pub", "id"),
        ],
        "next": None,
    }
    shows = list(fetch_followed_shows(sp))
    assert [s["name"] for s in shows] == ["Valid"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_spotify.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `spotify.py`**

Create `spotify_to_opml/spotify.py`:

```python
"""Spotify OAuth + followed-show fetcher (wrapper around spotipy)."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

import spotipy
from spotipy.oauth2 import SpotifyOAuth


SPOTIFY_SCOPE = "user-library-read"
DEFAULT_CACHE_PATH = Path.home() / ".cache" / "spotify-to-opml" / "token.json"


def make_spotify_client(
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    cache_path: Path = DEFAULT_CACHE_PATH,
) -> spotipy.Spotify:
    """Build an authenticated spotipy client. Triggers browser OAuth on first run."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    auth = SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        scope=SPOTIFY_SCOPE,
        cache_path=str(cache_path),
        open_browser=True,
    )
    return spotipy.Spotify(auth_manager=auth)


def fetch_followed_shows(sp: spotipy.Spotify) -> Iterator[dict]:
    """Yield {name, publisher, description, spotify_url} for every followed show."""
    page = sp.current_user_saved_shows(limit=50)
    while True:
        for item in page.get("items", []):
            show = item.get("show")
            if not show:
                continue
            yield {
                "name": show.get("name", ""),
                "publisher": show.get("publisher", ""),
                "description": show.get("description", ""),
                "spotify_url": (show.get("external_urls") or {}).get("spotify", ""),
            }
        if not page.get("next"):
            break
        page = sp.next(page)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_spotify.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add spotify_to_opml/spotify.py tests/test_spotify.py
git commit -m "feat(spotify): add followed-show fetcher with pagination"
```

---

## Task 7: CLI orchestration

**Files:**
- Create: `spotify_to_opml/cli.py`
- Create: `spotify_to_opml/__main__.py`

Wires the three units together, prints the summary, writes output files. This is mostly glue — we add one integration-style test that runs end-to-end with all HTTP calls mocked.

- [ ] **Step 1: Implement `cli.py`**

Create `spotify_to_opml/cli.py`:

```python
"""End-to-end orchestration: Spotify → resolver → OPML."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .opml import write_opml
from .resolver import PodcastIndexClient, classify_show
from .spotify import fetch_followed_shows, make_spotify_client


log = logging.getLogger("spotify_to_opml")


def _require_env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        sys.exit(f"Missing required env var: {name} (see .env.example)")
    return val


def run(output_dir: Path = Path(".")) -> int:
    load_dotenv()
    sp = make_spotify_client(
        client_id=_require_env("SPOTIFY_CLIENT_ID"),
        client_secret=_require_env("SPOTIFY_CLIENT_SECRET"),
        redirect_uri=os.environ.get(
            "SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"
        ),
    )
    pi = PodcastIndexClient(
        api_key=_require_env("PODCASTINDEX_API_KEY"),
        api_secret=_require_env("PODCASTINDEX_API_SECRET"),
    )

    shows = list(fetch_followed_shows(sp))
    log.info("Fetched %d shows from Spotify", len(shows))

    matched, review, unmatched = [], [], []
    for show in shows:
        try:
            candidates = pi.search_byterm(show["name"])
        except Exception as exc:
            log.warning("Podcast Index lookup failed for %r: %s", show["name"], exc)
            candidates = []
        result = classify_show(show, candidates)
        if result["bucket"] == "matched":
            matched.append({"name": result["name"], "feedUrl": result["feedUrl"]})
        elif result["bucket"] == "review":
            review.append(result)
            matched.append({"name": result["name"], "feedUrl": result["feedUrl"]})
        else:
            unmatched.append(result)

    opml_path = output_dir / "subscriptions.opml"
    write_opml(matched, opml_path)

    if review:
        (output_dir / "review.txt").write_text(
            "\n".join(
                f"{r['name']} (publisher={r['publisher']}, score={r['score']}, "
                f"feed={r['feedUrl']})"
                for r in review
            ) + "\n",
            encoding="utf-8",
        )
    if unmatched:
        (output_dir / "unmatched.txt").write_text(
            "\n".join(
                f"{u['name']} (publisher={u['publisher']}, spotify={u['spotify_url']})"
                for u in unmatched
            ) + "\n",
            encoding="utf-8",
        )

    print(f"Total Spotify shows:  {len(shows)}")
    print(f"Matched (in OPML):    {len(matched)}"
          + (f"   ({len(review)} need review — see review.txt)" if review else ""))
    print(f"Unmatched:            {len(unmatched)}"
          + ("   (see unmatched.txt)" if unmatched else ""))
    print(f"Output: {opml_path}")
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    return run()
```

- [ ] **Step 2: Implement `__main__.py`**

Create `spotify_to_opml/__main__.py`:

```python
from spotify_to_opml.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 3: Add an end-to-end test with mocks**

Create `tests/test_cli.py`:

```python
from pathlib import Path
from unittest.mock import patch, MagicMock

from spotify_to_opml.cli import run


def test_end_to_end_run(tmp_path, monkeypatch):
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "x")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "x")
    monkeypatch.setenv("PODCASTINDEX_API_KEY", "k")
    monkeypatch.setenv("PODCASTINDEX_API_SECRET", "s")

    fake_sp = MagicMock()
    fake_sp.current_user_saved_shows.return_value = {
        "items": [
            {"show": {"name": "Darknet Diaries", "publisher": "Jack Rhysider",
                      "description": "", "external_urls": {"spotify": "https://x"}}},
            {"show": {"name": "Totally Fake Show", "publisher": "Nobody",
                      "description": "", "external_urls": {"spotify": "https://y"}}},
        ],
        "next": None,
    }

    fake_pi = MagicMock()

    def fake_search(term):
        if term == "Darknet Diaries":
            return [{"title": "Darknet Diaries", "author": "Jack Rhysider",
                     "url": "https://feeds.example/dd", "dead": 0}]
        return []

    fake_pi.search_byterm.side_effect = fake_search

    with patch("spotify_to_opml.cli.make_spotify_client", return_value=fake_sp), \
         patch("spotify_to_opml.cli.PodcastIndexClient", return_value=fake_pi):
        rc = run(output_dir=tmp_path)

    assert rc == 0
    opml = (tmp_path / "subscriptions.opml").read_text()
    assert "Darknet Diaries" in opml
    assert "https://feeds.example/dd" in opml
    assert "Totally Fake Show" not in opml

    unmatched = (tmp_path / "unmatched.txt").read_text()
    assert "Totally Fake Show" in unmatched
```

- [ ] **Step 4: Run all tests**

Run: `pytest -v`
Expected: 19 passed (5 opml + 14 resolver + 4 spotify + 1 cli) — exact count may shift slightly based on prior tasks, but all green.

- [ ] **Step 5: Commit**

```bash
git add spotify_to_opml/cli.py spotify_to_opml/__main__.py tests/test_cli.py
git commit -m "feat(cli): wire spotify, resolver, opml into end-to-end run"
```

---

## Task 8: Smoke test on a real account + final polish

**Files:**
- Modify: `README.md` (only if anything was inaccurate)

This is the acceptance step from the spec. Run the script for real, verify the three acceptance criteria.

- [ ] **Step 1: Confirm `.env` is filled in**

```bash
test -f .env && grep -q SPOTIFY_CLIENT_ID .env && echo "OK" || echo "Fill .env first"
```

If not filled, follow `README.md` "Get credentials" section.

- [ ] **Step 2: Run the script end-to-end**

```bash
source .venv/bin/activate
python -m spotify_to_opml
```

Expected: browser opens, you authorize, script prints a summary like:
```
Total Spotify shows:  47
Matched (in OPML):    44   (3 need review — see review.txt)
Unmatched:            3   (see unmatched.txt)
Output: subscriptions.opml
```

- [ ] **Step 3: Verify acceptance criterion 1 — no shows lost**

```bash
python -c "
import xml.etree.ElementTree as ET
tree = ET.parse('subscriptions.opml')
opml_count = len(tree.findall('.//outline'))
import os
review_count = sum(1 for _ in open('review.txt')) if os.path.exists('review.txt') else 0
unmatched_count = sum(1 for _ in open('unmatched.txt')) if os.path.exists('unmatched.txt') else 0
print(f'OPML entries: {opml_count}')
print(f'Review: {review_count}')
print(f'Unmatched: {unmatched_count}')
print(f'Total: {opml_count + unmatched_count} (review entries are also in OPML)')
"
```

Expected: `opml_count + unmatched_count` equals the "Total Spotify shows" the script reported.

- [ ] **Step 4: Verify acceptance criterion 2 — AntennaPod imports**

Manual: transfer `subscriptions.opml` to your phone, install AntennaPod from F-Droid, set up gpodder.net sync, then Settings → Import/Export → Import OPML. Confirm AntennaPod reports the same number of feeds as `opml_count`.

- [ ] **Step 5: Verify acceptance criterion 3 — feeds work**

Spot-check 3-5 feeds in AntennaPod: tap into each, confirm the latest episode loads.

- [ ] **Step 6: Verify acceptance criterion 4 — idempotent re-run**

```bash
mv subscriptions.opml subscriptions.opml.first
python -m spotify_to_opml
diff subscriptions.opml subscriptions.opml.first && echo "IDEMPOTENT" || echo "DIFFERENT"
rm subscriptions.opml.first
```

Expected: `IDEMPOTENT` (same shows in same order produce same OPML).

- [ ] **Step 7: If smoke test reveals README inaccuracies, fix and commit**

```bash
# Only if needed:
git add README.md
git commit -m "docs: clarify <whatever was off>"
```

- [ ] **Step 8: Done — ready to push to GitHub**

```bash
git log --oneline
# Create GitHub repo via UI, then:
# git remote add origin git@github.com:qmouty/spotify-to-opml.git
# git push -u origin main
```

---

## Summary of artifacts produced

- `subscriptions.opml` — primary deliverable, imported into AntennaPod
- `review.txt` — low-confidence matches for manual review
- `unmatched.txt` — shows requiring manual RSS lookup
- `~/.cache/spotify-to-opml/token.json` — Spotify token cache (persists between runs)
