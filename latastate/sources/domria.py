"""DOM.RIA on sample data, until there is an API key.

The samples exercise the shared steps in tests and dry runs. They are invented,
so the monitor never posts them to the group. The field names in the sample file
are our own; check them against the real API when connecting it.
"""

import json
from datetime import datetime
from pathlib import Path

from ..models import Listing

NAME = "DOM.RIA"
_SAMPLE = Path(__file__).with_name("domria_sample.json")


def sample() -> list[Listing]:
    return [
        Listing(source=NAME, **{**item, "created": datetime.fromisoformat(item["created"])})
        for item in json.loads(_SAMPLE.read_text(encoding="utf-8"))
    ]
