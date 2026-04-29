# Spotify → OPML Podcast Migration

**Date:** 2026-04-28
**Status:** Approved (design); implementation plan pending
**Owner:** quentin.mouty@ovhcloud.com

## Goal

Provide a small, repeatable Python tool that exports the user's podcast subscriptions from Spotify and produces a standard OPML 2.0 file ready to import into an open-source podcast app (target: AntennaPod with gpodder.net sync).

## Non-goals

- Preserving listened-episode / play-position state (de-scoped: nice-to-have, not worth the effort given Spotify exposes no such API and the data export takes 1–30 days).
- Multi-user support, persistent server, or a UI. This is a one-shot CLI run by the owner.
- Supporting non-podcast Spotify content (music, audiobooks).
- Migrating to a specific app *programmatically*. The output is a portable OPML file; importing into the target app is a manual step the user performs once.

## High-level approach

1. OAuth into Spotify, paginate `GET /me/shows` to collect subscribed podcasts.
2. For each show, resolve its public RSS feed URL via the Podcast Index API (Spotify does not expose RSS).
3. Emit a standard OPML 2.0 file containing the resolved feeds.
4. Write `unmatched.txt` (no RSS feed found) and `review.txt` (low-confidence matches) for manual cleanup.
5. User imports `subscriptions.opml` into AntennaPod.

## Architecture

A single Python script `spotify_to_opml.py` composed of three logical units with plain-data interfaces (lists/dicts), so any unit can be swapped without touching the others.

### Unit 1 — Spotify show fetcher

- **Responsibility:** authenticate to Spotify and return the user's followed shows.
- **Auth:** OAuth 2.0 Authorization Code flow with PKCE. Scope: `user-library-read`. Redirect URI: `http://127.0.0.1:8888/callback` (loopback; must be registered in the user's Spotify Developer app).
- **API call:** `GET https://api.spotify.com/v1/me/shows?limit=50` paginated until `next` is null.
- **Output:** `list[{name: str, publisher: str, spotify_url: str, description: str}]`.
- **Token cache:** stored in `~/.cache/spotify-to-opml/token.json` (mode 0600) so subsequent runs don't re-prompt.

### Unit 2 — RSS resolver (iTunes Search)

- **Responsibility:** map a `(name, publisher)` pair to an RSS feed URL.
- **API call:** `GET https://itunes.apple.com/search?term=<name>&entity=podcast&limit=5` (no auth, no key).
- **Why iTunes Search:** Podcast Index was the original choice but blocks signups from common email providers. iTunes Search is free, key-less, and Apple's directory contains nearly every published podcast with `feedUrl` exposed directly.
- **Normalization:** the iTunes response is mapped to the internal candidate shape `{title, author, url, dead}` (`trackName` → `title`, `artistName` → `author`, `feedUrl` → `url`, `dead` always `0` since iTunes prunes dead feeds). Results without a `feedUrl` (Apple-only shows) are skipped.
- **Scoring:** for each candidate feed in the response:
  - +3 if `title` matches `name` exactly (case-insensitive)
  - +2 if `title` is a fuzzy match (Jaccard >= 0.6 on token sets — chosen so that "X" matches "X Podcast" / "X Show", which have Jaccard 0.667)
  - +2 if `author` matches `publisher` (case-insensitive substring)
  - +1 if the feed is currently live (`dead == 0`)
- **Decision:**
  - score >= 5 → confident match, kept
  - 3 ≤ score < 5 → low-confidence, included in OPML AND listed in `review.txt`
  - score < 3 → unmatched, listed in `unmatched.txt`, NOT in OPML
- **Output:** `(matched: list[{name, feedUrl}], review: list[{name, feedUrl, reason}], unmatched: list[{name, publisher, spotify_url}])`.

### Unit 3 — OPML writer

- **Responsibility:** serialize matched feeds to OPML 2.0.
- **Format:** standard `<opml version="2.0"><body><outline type="rss" text=… title=… xmlUrl=… /></body></opml>`.
- **Output:** `subscriptions.opml` in the project root.

## Data flow

```
[Spotify OAuth]
      ↓
[GET /me/shows]  ──→  list[{name, publisher, spotify_url, …}]
      ↓
[Podcast Index lookup, per show]
      ↓
   ┌──────────────┬──────────────┬──────────────┐
   │ matched      │ review       │ unmatched    │
   │  (score≥5)   │  (3≤score<5) │  (score<3)   │
   └──────┬───────┴──────┬───────┴──────┬───────┘
          ↓              ↓              ↓
    subscriptions.opml   review.txt   unmatched.txt
```

## Configuration

Stored in a `.env` file in the project root, gitignored:

```env
SPOTIFY_CLIENT_ID=...
SPOTIFY_CLIENT_SECRET=...
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
```

A `.env.example` checked into the repo documents the required keys.

### One-time setup the user performs

1. Create a Spotify app at <https://developer.spotify.com/dashboard> → copy Client ID/Secret → register the redirect URI above.
2. Copy `.env.example` → `.env` and fill in the Spotify values.

(No second account needed — iTunes Search requires no key.)

## Error handling

| Condition | Behavior |
|---|---|
| Spotify rate limit (429) | Honor `Retry-After`, retry up to 3 times with exponential backoff |
| iTunes rate limit | Same |
| Token expired | Auto-refresh using stored refresh token; if refresh fails, redo OAuth |
| Unmatched show | Append to `unmatched.txt`, continue run |
| Low-confidence match | Include in OPML, log to `review.txt`, continue run |
| Network error on a single show | Log and continue; don't fail the whole run |
| Hard auth failure | Print actionable error, exit non-zero |

The run prints a summary at the end:
```
Total Spotify shows:  47
Matched (in OPML):    44   (3 need review — see review.txt)
Unmatched:             3   (see unmatched.txt)
Output: subscriptions.opml
```

## Testing

This is a one-shot script for personal use; formal unit tests are not in scope. Acceptance criteria:

- `len(matched) + len(review) + len(unmatched) == Spotify show count` (no shows silently lost)
- AntennaPod's "Import OPML" reports the same number of feeds as `len(matched)`
- Spot-check 3–5 imported feeds: tap each, confirm the latest episode loads
- Re-running the script is idempotent (same OPML produced for unchanged Spotify subscriptions)

If any unit grows enough to warrant unit tests later, the plain-data boundaries make that straightforward.

## Target app setup (manual, downstream of the script)

1. Install **AntennaPod** from F-Droid (preferred) or Play Store.
2. **Settings → Synchronization → gpodder.net** → create free account → log in.
3. **Settings → Import/Export → Import OPML** → select `subscriptions.opml`.
4. (Optional, desktop) Install **gPodder** desktop client → log into the same gpodder.net account → subscriptions sync automatically. Covers the "occasional desktop" use case.

## Project layout

```
spotify-to-opml/
├── .env.example
├── .gitignore
├── README.md
├── docs/
│   └── superpowers/
│       └── specs/
│           └── 2026-04-28-spotify-to-opml-migration-design.md  # this file
├── spotify_to_opml.py
└── pyproject.toml   # or requirements.txt — TBD in implementation plan
```

## Open questions for the implementation plan

- Library choice: hand-rolled `requests` calls vs. `spotipy` (Spotify) and the official Podcast Index Python SDK. Default toward `spotipy` + a thin Podcast Index wrapper to minimize boilerplate.
- Packaging: `pyproject.toml` + `uv` vs. `requirements.txt`. Default: `pyproject.toml` for cleanliness, runnable via `uv run`.
- Logging: simple `print` vs. `logging` module. Default: `logging` at INFO level, `--verbose` flag bumps to DEBUG.

These are deliberately deferred to the implementation plan — they don't change the design, only its execution.
