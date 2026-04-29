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
