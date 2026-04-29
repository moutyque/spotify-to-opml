"""OPML 2.0 emitter for podcast subscription lists."""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape


def _attr(value: str) -> str:
    """Return a double-quoted XML attribute value with all special chars escaped."""
    escaped = escape(value, {'"': "&quot;"})
    return f'"{escaped}"'


def build_opml_document(feeds: list[dict]) -> str:
    """Build an OPML 2.0 document from a list of {name, feedUrl} dicts."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head>",
        "    <title>Podcast subscriptions exported from Spotify</title>",
        "  </head>",
        "  <body>",
    ]
    for feed in feeds:
        name = _attr(feed["name"])
        url = _attr(feed["feedUrl"])
        lines.append(f'    <outline type="rss" text={name} title={name} xmlUrl={url} />')
    lines.append("  </body>")
    lines.append("</opml>")
    return "\n".join(lines) + "\n"


def write_opml(feeds: list[dict], path: Path) -> None:
    """Write OPML to disk."""
    path.write_text(build_opml_document(feeds), encoding="utf-8")
