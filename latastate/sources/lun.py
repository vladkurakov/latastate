"""Reads LUN, which shows its own ads and those of rieltor.ua.

rieltor.ua itself turns GitHub's servers away, so LUN is how its ads get here.
LUN asks robots not to open "?page=" addresses. Only the first page of each area
is read, with the newest 20 or so ads, which is why Kyiv and Lviv are read by district.
"""

import json
import re
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from functools import partial

from .. import extract
from ..models import Listing
from . import Check, SourceError, Window
from .web import download

NAME = "LUN"
_BASE = "https://lun.ua/rent/"
_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_SITES = {"rieltor.ua": "Rieltor", "lun.ua": NAME}


def _long_text(data: str, key: str) -> str:
    """Long texts are stored apart, as "<key>:T<length in bytes, hex>,<text>"."""
    row = rf"{key}:T([0-9a-f]+),"
    # The text before it may end in a digit, with nothing in between, so the key can look longer than it is.
    m = re.search(rf"(?<![0-9a-f]){row}", data) or re.search(row, data)
    if not m:
        return ""
    size = int(m[1], 16)
    return data[m.end():m.end() + size].encode()[:size].decode(errors="ignore")


def _ads(page: str) -> list[dict]:
    data = "".join(json.loads(chunk) for chunk in _CHUNK.findall(page))
    decoder, ads = json.JSONDecoder(), {}
    for match in re.finditer(r'\{"id":\d+,"urlRaw"', data):
        ad, _ = decoder.raw_decode(data, match.start())
        if re.fullmatch(r"\$[0-9a-f]+", ad["text"] or ""):
            ad["text"] = _long_text(data, ad["text"][1:])
        ads[ad["id"]] = ad
    return list(ads.values())


def parse_ad(ad: dict) -> Listing:
    places = {place["type"]: place["name"] for place in ad["geoEntities"]}
    if ad["header"]:
        street, house = extract.listed_address(ad["header"])
    else:
        street, house = extract.listed_address(f"{places.get('street', '')}, {places.get('house', '')}")
    text = ad["text"] or ""
    site = ad["site"]["displayName"]
    return Listing(
        source=_SITES.get(site, site), id=str(ad["id"]), url=ad["urlRaw"], city=places.get("city", ""),
        title="", description=text,  # the site's heading is only the address
        kind=", ".join(aim["name"] for aim in ad.get("aim") or []),
        area=ad["areaTotal"], floor=ad["floor"] if ad["floor"] is not None else extract.floor(text),
        price=ad["price"], currency=(ad["currency"] or "uah").upper(),
        district=places.get("district"), street=street, house=house,
        created=datetime.fromisoformat(ad["insertTime"]).replace(tzinfo=timezone.utc),
    )


def parse_page(page: str) -> list[Listing]:
    try:
        ads = [parse_ad(ad) for ad in _ads(page)]
    except (KeyError, TypeError, ValueError) as error:
        raise SourceError(f"the listing data changed its shape: {error!r}") from error
    if not ads:
        raise SourceError("the page has no listing data")
    return ads


def fetch(city: dict, window: Window, get: Callable[[str], str] = download) -> Iterator[Listing]:
    region = city.get("lun_region", "kyiv")
    for area in city["lun"]:
        ads = parse_page(get(f"{_BASE}{region}/{area}"))
        yield from (listing for listing in ads if listing.city == city["name"])


def checks(settings: dict) -> list[Check]:
    return [Check(NAME, city["name"], partial(fetch, city)) for city in settings["cities"] if "lun" in city]
