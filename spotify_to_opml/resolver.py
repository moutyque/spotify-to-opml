"""Podcast Index resolver: maps Spotify shows to RSS feed URLs with confidence scoring."""
from __future__ import annotations

import hashlib
import re
import time
from typing import Any

import requests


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
      +2 fuzzy title match (Jaccard >= 0.6)  — only if not exact
      +2 author/publisher match (case-insensitive substring, either direction)
      +1 feed is live (dead == 0)
    """
    title = (candidate.get("title") or "").strip()
    author = (candidate.get("author") or "").strip()
    dead = int(candidate.get("dead", 0) or 0)

    score = 0

    if title.lower() == spotify_name.lower():
        score += 3
    elif jaccard_similarity(title, spotify_name) >= 0.6:
        score += 2

    if author and spotify_publisher:
        a_lo, p_lo = author.lower(), spotify_publisher.lower()
        if a_lo in p_lo or p_lo in a_lo:
            score += 2

    if dead == 0:
        score += 1

    return score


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
