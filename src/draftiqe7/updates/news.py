"""What the News page reads: the publisher's notices as the hero data's update keeps them.

No channel of its own, since nothing is asked for: the screens may not reach ingest/, so
this is their way to the kept file and to what ingest/news.py reads in it.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.ingest.news import Matters, Post, matters, plain, read_posts
from draftiqe7.ingest.notices import NoticeError
from draftiqe7.ingest.sources import STEAMNEWS

CACHE = "import_cache"  # where the hero data's update keeps what it fetched


class KeptNotices:
    def __init__(self, directory: Path, now: Callable[[], datetime]) -> None:
        self._fetch = Fetcher(directory / CACHE, offline=True, now=now)

    def content(self) -> bytes | None:
        """Steam's answer as it was fetched last. None if there is none."""
        try:
            return self._fetch.get(STEAMNEWS["url"])
        except (FetchError, OSError):
            return None

    def age(self) -> timedelta | None:
        """How long ago it was fetched or confirmed."""
        return self._fetch.age(STEAMNEWS["url"])


__all__ = ["KeptNotices", "Matters", "NoticeError", "Post", "key", "matters", "plain",
           "read_posts"]
