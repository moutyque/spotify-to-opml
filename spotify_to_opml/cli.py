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
