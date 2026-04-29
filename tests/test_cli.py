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
