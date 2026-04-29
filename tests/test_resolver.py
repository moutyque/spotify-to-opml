import hashlib

import responses

from spotify_to_opml.resolver import (
    PodcastIndexClient,
    classify_show,
    jaccard_similarity,
    score_candidate,
)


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


# --- classify_show ---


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


# --- PodcastIndexClient ---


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
    url = responses.calls[0].request.url
    assert "q=Darknet+Diaries" in url or "q=Darknet%20Diaries" in url
