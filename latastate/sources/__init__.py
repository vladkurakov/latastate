from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from ..models import Listing


class SourceError(Exception):
    """The site refused the request or its pages no longer look as expected."""


@dataclass
class Window:
    """What a run still needs from a site."""
    since: datetime | None  # the previous check, with some overlap; None on the first
    is_posted: Callable[[Listing], bool]
    is_known: Callable[[Listing], bool]  # already posted, with the same price and its text saved


@dataclass
class Check:
    """One part of a site that is read, and can fail, on its own."""
    source: str
    area: str
    read: Callable[[Window], Iterable[Listing]]

    @property
    def name(self) -> str:
        return f"{self.source} {self.area}"
