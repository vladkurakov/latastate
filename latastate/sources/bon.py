"""Reads BON.ua: search pages give the date and price, each ad's own page the rest."""

import re
from collections.abc import Callable, Iterator
from datetime import datetime
from functools import partial
from zoneinfo import ZoneInfo

from .. import extract
from ..models import Listing
from . import Check, SourceError, Window
from .web import PageGone, download, plain

NAME = "BON"
_SITE = "https://bon.ua"
_SEARCH = _SITE + "/nedvizhimost/arenda-komercheskoy-nedvizhimosti/"
_CARD = re.compile(
    r'data-id="(?P<id>\d+)".*?m-price-wrap">(?P<price>.*?)</p>.*?href="(?P<url>[^"]+)" class="m-title">(?P<title>.*?)</a>'
    r'.*?class="m-region">(?P<city>.*?)</li>.*?m-date">\s*(?P<date>\d\d\.\d\d\.\d{4})', re.S)
_DESCRIPTION = re.compile(r'class="card-description">(.*?)</div>', re.S)
_CURRENCIES = {"$": "USD", "€": "EUR"}
_KYIV = ZoneInfo("Europe/Kyiv")


def parse_page(page: str) -> list[Listing]:
    cards = re.split(r'<div class="msg-one', page)[1:]
    ads = []
    for card in cards:
        m = _CARD.search(card)
        if not m:
            continue  # an ad without a price, or a banner
        price = plain(m["price"])
        digits = re.sub(r"[^\d]", "", price)
        ads.append(Listing(
            source=NAME, id=m["id"], url=_SITE + m["url"], city=plain(m["city"]), title=" ".join(plain(m["title"]).split()),
            price=float(digits) if digits else None,
            currency=next((code for sign, code in _CURRENCIES.items() if sign in price), "UAH"),
            created=datetime.strptime(m["date"], "%d.%m.%Y").replace(tzinfo=_KYIV),
        ))
    if not ads:
        raise SourceError("the page has no listings")
    return ads


def add_details(listing: Listing, page: str) -> None:
    m = _DESCRIPTION.search(page)
    if not m:
        raise SourceError("an ad has no description")
    listing.description = plain(m[1])
    listing.area = extract.area(listing.text)
    listing.floor = extract.floor(listing.text)
    # Agencies title their ads "офісне приміщення Київ, Дарницький, Дніпровська 26ж".
    m = re.search(rf"{listing.city}, ([^,]+), (.+?)(?:\s(\d+\s?[а-яіїєґ]?(?:/\d+)?))?$", listing.title, re.I)
    if m:
        listing.district, listing.street, listing.house = m[1], m[2], m[3]
    else:
        listing.street, listing.house = extract.address(listing.text)


def fetch(city: dict, window: Window, get: Callable[[str], str] = download) -> Iterator[Listing]:
    # Some 10 ads a day appear in Kyiv and a page holds 30, so the first page is enough.
    for listing in parse_page(get(_SEARCH + city["bon"])):
        if listing.city != city["name"]:
            continue
        if listing.created >= window.oldest and not window.is_seen(NAME, listing.id):
            try:
                add_details(listing, get(listing.url))
            except PageGone:
                continue
        yield listing


def checks(settings: dict) -> list[Check]:
    return [Check(NAME, city["name"], partial(fetch, city)) for city in settings["cities"] if "bon" in city]
