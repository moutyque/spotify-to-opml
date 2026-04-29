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
