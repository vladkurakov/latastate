"""Reads Domik.ua, whose search pages carry the listings as JSON.

The site gets about one new commercial ad a day and can't be read newest first,
so every page of the Kyiv region, and of each city outside it, is read each time.
"""

import html
import json
import math
import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import datetime
from functools import partial

from .. import extract
from ..models import Listing
from . import Check, SourceError, Window
from .web import PageGone, download, plain

NAME = "Domik"
_SITE = "https://domik.ua"
_KYIV_REGION = "kiyivska-obl"
_CATEGORIES = {
    "primischennya-vilnogo-priznachennya": "вільне призначення",
    "torgovelne-primischennya": "торгівля",
    "ofis": "офіси",
    "sklad": "склади",
    "virobniche-primischennya": "виробництво",
    "budivlyu": "будівлі",
    "gotoviy-biznes": "бізнес",
}
_KINDS = {"ofis": "офіс", "sklad": "склад", "virobniche-primischennya": "виробництво"}  # categories that say what the premises are
_DATA = re.compile(r'id="__preloadString" data-json="([^"]*)"')
_CITY = re.compile(r"(?:^|, )(?:м\.|с\.|смт\.?) ?([^,]+)(?:, |$)")


def parse_ad(ad: dict) -> Listing:
    path = ad["location_path"] or ""
    m = _CITY.search(path)
    if m:
        city, address = m[1].strip(), path[m.end():]
    else:  # "Київ, Драгоманова вул., 44А"
        city, _, address = path.partition(", ")
    street, house = extract.listed_address(address)
    text = plain(ad["public_info"] or "")
    params = ad["paramsText"][0] if ad["paramsText"] else ""
    floor = re.match(r"(\d+) поверх із", params)
    if floor:
        floor = int(floor[1])
    else:
        floor = 0 if re.match(r"цоколь|підвал|напівпідвал", params, re.I) else extract.floor(text)
    price = ad["price"] or {}
    return Listing(
        source=NAME, id=str(ad["id"]), url=_SITE + ad["url"], city=city, title=ad["header"] or "", description=text,
        area=extract.area(ad["paramsShortText"] or ""), floor=floor,
        price=price.get("mainPrice"), currency=price.get("name_standart") or "UAH",
        street=street, house=house, created=datetime.fromisoformat(ad["date_add"]),
    )


def parse_page(page: str) -> tuple[list[Listing], int]:
    """(listings, total number of listings in the category)"""
    m = _DATA.search(page)
    data = html.unescape(m[1]) if m else ""
    start = data.find('"listData":{')
    if start < 0:
        raise SourceError("the page has no listing data")
    try:
        results, _ = json.JSONDecoder().raw_decode(data, start + len('"listData":'))
        return [parse_ad(ad) for ad in results["data"]], results["count"]
    except (KeyError, TypeError, ValueError) as error:
        raise SourceError(f"the listing data changed its shape: {error!r}") from error


def fetch(category: str, place: str, cities: set[str], window: Window, get: Callable[[str], str] = download) -> Iterator[Listing]:
    url = f"{_SITE}/uk/znyati-{category}-{place}"
    try:
        ads, total = parse_page(get(url))
    except PageGone:  # how Domik shows a category with no ads
        return
    kind = _KINDS.get(category, "")
    pages = math.ceil(total / len(ads)) if ads else 0
    yield from (replace(ad, kind=kind) for ad in ads if ad.city in cities)
    for page in range(2, pages + 1):
        try:
            ads, _ = parse_page(get(f"{url}/page-{page}"))
        except PageGone:
            return
        yield from (replace(ad, kind=kind) for ad in ads if ad.city in cities)


def checks(settings: dict) -> list[Check]:
    region = {city["name"] for city in settings["cities"] if "domik" not in city}
    found = [Check(NAME, area, partial(fetch, category, _KYIV_REGION, region)) for category, area in _CATEGORIES.items()]
    for city in settings["cities"]:
        if "domik" in city:
            found += [Check(NAME, f"{city['name']}, {area}", partial(fetch, category, city["domik"], {city["name"]}))
                      for category, area in _CATEGORIES.items()]
    return found
