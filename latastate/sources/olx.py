"""Reads OLX search pages, which carry the listings as JSON for the site's own scripts."""

import json
import re
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import partial

from .. import extract
from ..models import Listing
from . import Check, SourceError, Window
from .web import download, plain

NAME = "OLX"
_BASE = "https://www.olx.ua/uk/nedvizhimost/kommercheskaya-nedvizhimost/arenda-kommercheskoy-nedvizhimosti/"
_MAX_RESULTS = 1000  # OLX shows no more than this for one search
# The site's sections that say what the premises are not; the rest are wanted.
_SECTIONS = {3690: "Офіс", 3691: "Виробництво", 3693: "Склад"}
_STATE = re.compile(r'__PRERENDERED_STATE__\s*=\s*("(?:[^"\\]|\\.)*")')


def search_url(city: str, area: tuple[int, int], page: int) -> str:
    query = {
        "search[order]": "created_at:desc",
        "search[filter_float_total_area:from]": area[0],
        "search[filter_float_total_area:to]": area[1],
    }
    if page > 1:
        query["page"] = page
    return f"{_BASE}{city}/?{urllib.parse.urlencode(query)}"


def _param(ad: dict, key: str, field: str = "normalizedValue"):
    return next((p.get(field) for p in ad["params"] if p["key"] == key), None)


def _number(ad: dict, key: str) -> float | None:
    value = _param(ad, key)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_ad(ad: dict) -> Listing:
    description = plain(ad.get("description") or "")
    title = " ".join(ad["title"].split())
    text = f"{title}\n{description}"
    price = (ad.get("price") or {}).get("regularPrice") or {}
    path = [part.strip() for part in (ad["location"].get("pathName") or "").split(",")]
    floor = _number(ad, "floor")
    if floor is None and _param(ad, "comm_re_location") == "basement":
        floor = 0
    kind = _param(ad, "comm_re_object_type", "value")
    if kind in (None, "Інший"):
        kind = _SECTIONS.get((ad.get("category") or {}).get("id"))
    street, house = extract.address(text)
    return Listing(
        source=NAME, id=str(ad["id"]), url=ad["url"], city=ad["location"]["cityName"],
        title=title, description=description,
        kind=kind or "",
        area=_number(ad, "total_area"),
        floor=int(floor) if floor is not None else extract.floor(text),
        price=price.get("value"), currency=price.get("currencyCode") or "UAH",
        district=path[2] if len(path) > 2 else None, street=street, house=house,
        created=datetime.fromisoformat(ad["createdTime"]),
    )


@dataclass
class Page:
    ads: list[Listing]
    pages: int
    results: int  # may be more than the pages can show


def parse_page(page: str) -> Page:
    match = _STATE.search(page)
    if not match:
        raise SourceError("the page has no listing data")
    try:
        results = json.loads(json.loads(match[1]))["listing"]["listing"]
        return Page([parse_ad(ad) for ad in results["ads"]], results["totalPages"], results["visibleElements"])
    except (KeyError, TypeError, ValueError) as error:
        raise SourceError(f"the listing data changed its shape: {error!r}") from error


def fetch(city: dict, filters: dict, window: Window, get: Callable[[str], str] = download) -> Iterator[Listing]:
    """Reads the whole search every time, since a new price doesn't move an ad to the front."""
    areas = [(filters["area_min"], filters["area_max"])]
    while areas:
        area = low, high = areas.pop()
        number = pages = 1
        while number <= pages:
            page = parse_page(get(search_url(city["olx"], area, number)))
            pages = page.pages
            if page.results > _MAX_RESULTS and high - low > 1:
                middle = (low + high) // 2
                areas += [(low, middle), (middle, high)]
                break
            yield from (listing for listing in page.ads if listing.city == city["name"])
            number += 1


def checks(settings: dict) -> list[Check]:
    return [Check(NAME, city["name"], partial(fetch, city, settings["filters"]))
            for city in settings["cities"] if "olx" in city]
