# spotify-to-opml

Export your Spotify podcast subscriptions to an OPML 2.0 file for import into AntennaPod, gPodder, Podcast Addict, or any open-source podcast app.

## Setup

With [`uv`](https://docs.astral.sh/uv/):

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
cp .env.example .env
# Fill in .env with your Spotify and Podcast Index credentials
```

Or with stdlib `venv` + `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

### Get credentials

Only Spotify needs an account; RSS resolution uses Apple's free, key-less iTunes Search API.

1. **Spotify** — create an app at <https://developer.spotify.com/dashboard>, copy Client ID/Secret, register redirect URI `http://127.0.0.1:8888/callback`.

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
