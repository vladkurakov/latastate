"""Reads OLX search pages, which carry the listings as JSON for the site's own scripts."""

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from datetime import datetime

from .. import extract
from ..models import Listing
from . import SourceError

NAME = "OLX"
_BASE = "https://www.olx.ua/uk/nedvizhimost/kommercheskaya-nedvizhimost/arenda-kommercheskoy-nedvizhimosti/"
_STATE = re.compile(r'__PRERENDERED_STATE__\s*=\s*("(?:[^"\\]|\\.)*")')
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "uk",
}


def download(url: str) -> str:
    for attempt in range(3):
        time.sleep(1.5 + attempt * 10)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=_HEADERS), timeout=40) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}"
            if error.code < 500 and error.code != 429:
                break
        except OSError as error:
            problem = str(error)
    raise SourceError(problem)


def search_url(city: str, filters: dict, page: int) -> str:
    query = {
        "search[order]": "created_at:desc",
        "search[filter_float_total_area:from]": filters["area_min"],
        "search[filter_float_total_area:to]": filters["area_max"],
    }
    if page > 1:
        query["page"] = page
    return f"{_BASE}{city}/?{urllib.parse.urlencode(query)}"


def _param(ad: dict, key: str) -> float | None:
    value = next((p.get("normalizedValue") for p in ad["params"] if p["key"] == key), None)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_ad(ad: dict) -> Listing:
    description = html.unescape(re.sub(r"<[^>]+>", " ", ad.get("description") or ""))
    title = " ".join(ad["title"].split())
    text = f"{title}\n{description}"
    price = (ad.get("price") or {}).get("regularPrice") or {}
    path = [part.strip() for part in (ad["location"].get("pathName") or "").split(",")]
    floor = _param(ad, "floor")
    street, house = extract.address(text)
    return Listing(
        source=NAME, id=str(ad["id"]), url=ad["url"], city=ad["location"]["cityName"],
        title=title, description=description,
        area=_param(ad, "total_area"),
        floor=int(floor) if floor is not None else extract.floor(text),
        price=price.get("value"), currency=price.get("currencyCode") or "UAH",
        district=path[2] if len(path) > 2 else None, street=street, house=house,
        created=datetime.fromisoformat(ad["createdTime"]),
        refreshed=datetime.fromisoformat(ad["lastRefreshTime"]),
    )


def parse_page(page: str) -> tuple[list[tuple[Listing, bool]], int]:
    """([(listing, is promoted)], total pages)"""
    match = _STATE.search(page)
    if not match:
        raise SourceError("the page has no listing data")
    try:
        results = json.loads(json.loads(match[1]))["listing"]["listing"]
        return [(parse_ad(ad), bool(ad.get("isPromoted"))) for ad in results["ads"]], results["totalPages"]
    except (KeyError, TypeError, ValueError) as error:
        raise SourceError(f"the listing data changed its shape: {error!r}") from error


def fetch(city: dict, filters: dict, since: datetime, get: Callable[[str], str] = download) -> Iterator[Listing]:
    """Listings of a city that were published or renewed after `since`."""
    page = total = 1
    while page <= total:
        ads, total = parse_page(get(search_url(city["olx"], filters, page)))
        yield from (listing for listing, _ in ads if listing.city == city["name"])
        # Pages run from newest to oldest, except for promoted ads, which are mixed in.
        regular = [listing.refreshed for listing, promoted in ads if not promoted]
        if regular and max(regular) < since:
            return
        page += 1
