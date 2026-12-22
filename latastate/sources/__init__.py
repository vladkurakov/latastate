from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..models import Listing


class SourceError(Exception):
    """The site refused the request or its pages no longer look as expected."""


@dataclass
class Window:
    """What a run still needs from a site."""
    since: datetime  # the previous check, with some overlap
    oldest: datetime  # ads published before this are never news
    is_seen: Callable[[str, str], bool]  # (source, id)


@dataclass
class Check:
    """One part of a site that is read, and can fail, on its own."""
    source: str
    area: str
    read: Callable[[Window], Iterable[Listing]]
    every: timedelta = timedelta(0)  # at most this often

    @property
    def name(self) -> str:
        return f"{self.source} {self.area}"
