"""Resolver: maps Spotify shows to RSS feed URLs via iTunes Search, with confidence scoring."""
from __future__ import annotations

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
    """Score a candidate (normalized {title, author, url, dead}) against the Spotify show.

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


ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
USER_AGENT = "spotify-to-opml/0.1 (+https://github.com/qmouty/spotify-to-opml)"


class ITunesSearchClient:
    """Free, key-less podcast search via Apple's iTunes Search API."""

    def __init__(self, *, timeout: float = 15.0, limit: int = 5) -> None:
        self._timeout = timeout
        self._limit = limit
        self._session = requests.Session()
        self._session.headers["User-Agent"] = USER_AGENT

    def _request(self, term: str) -> requests.Response:
        return self._session.get(
            ITUNES_SEARCH_URL,
            params={"term": term, "entity": "podcast", "limit": self._limit},
            timeout=self._timeout,
        )

    def search_byterm(self, term: str) -> list[dict[str, Any]]:
        """Search for podcasts by term; returns normalized candidate dicts.

        Each candidate has the shape expected by `score_candidate`:
            {title, author, url, dead}
        Results without a `feedUrl` (Apple-only shows) are skipped.
        """
        resp = self._request(term)
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "5"))
            time.sleep(retry_after)
            resp = self._request(term)
        resp.raise_for_status()
        results = resp.json().get("results", []) or []
        return [
            {
                "title": r.get("trackName") or r.get("collectionName") or "",
                "author": r.get("artistName") or "",
                "url": r["feedUrl"],
                "dead": 0,  # iTunes prunes dead feeds; treat surfaced results as live
            }
            for r in results
            if r.get("feedUrl")
        ]
