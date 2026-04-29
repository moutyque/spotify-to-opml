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
