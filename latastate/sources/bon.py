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
    r'data-id="(?P<id>\d+)".*?href="(?P<url>[^"]+)" class="m-title">(?P<title>.*?)</a>'
    r'.*?class="m-region">(?P<city>.*?)</li>.*?m-date">\s*(?P<date>\d\d\.\d\d\.\d{4})', re.S)
_PRICE = re.compile(r'm-price-wrap">(.*?)</p>', re.S)
_DESCRIPTION = re.compile(r'class="card-description">(.*?)</div>', re.S)
_CURRENCIES = {"$": "USD", "€": "EUR"}
_KYIV = ZoneInfo("Europe/Kyiv")


def parse_page(page: str) -> list[Listing]:
    cards = re.split(r'<div class="msg-one', page)[1:]
    ads = []
    for card in cards:
        m = _CARD.search(card)
        if not m:
            continue  # a banner
        price = _PRICE.search(card)
        price = plain(price[1]) if price else ""
        # "7 474.5 грн.": BON converts dollar prices, which leaves fractions.
        amount = re.search(r"\d+(?:[.,]\d+)?", re.sub(r"\s|[.,](?=\d{3}(?!\d))", "", price))
        ads.append(Listing(
            source=NAME, id=m["id"], url=_SITE + m["url"], city=plain(m["city"]), title=" ".join(plain(m["title"]).split()),
            price=float(amount[0].replace(",", ".")) if amount else None,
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
    url = _SEARCH + city["bon"]
    number = pages = 1
    while number <= pages:
        page = get(url if number == 1 else f"{url}/page/{number}")
        ads = parse_page(page)
        pages = max([pages, *map(int, re.findall(rf"/{city['bon']}/page/(\d+)", page))])
        for listing in ads:
            if listing.city != city["name"]:
                continue
            if window.is_known(listing):
                yield listing
                continue
            # An older ad was looked at before and didn't match, unless it was posted and has a new price.
            # Dates have no time, so the whole day of the previous check is read again.
            old = window.since and listing.created.date() < window.since.astimezone(_KYIV).date()
            if old and not window.is_posted(listing):
                continue
            try:
                add_details(listing, get(listing.url))
            except PageGone:
                continue
            except SourceError:
                if window.is_posted(listing):
                    continue  # its details can wait for the next check
                raise
            yield listing
        number += 1


def checks(settings: dict) -> list[Check]:
    return [Check(NAME, city["name"], partial(fetch, city)) for city in settings["cities"] if "bon" in city]
