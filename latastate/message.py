"""Turns a listing into the one-line message shown in the group."""

from . import extract
from .models import Listing

_CURRENCY = {"UAH": "грн", "USD": "дол.", "EUR": "євро"}
# No Kyiv premises rent this cheaply in total, so such a price is per square metre.
_PER_METRE_BELOW = {"UAH": 30, "USD": 0.7, "EUR": 0.7}


def _number(value: float) -> str:
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return text.replace(",", " ").replace(".", ",")


def _money(price: float, currency: str) -> str:
    return f"{_number(round(price))} {_CURRENCY.get(currency, currency)}"


def _price(listing: Listing) -> str:
    if not listing.price:
        return "вартість оренди не вказана"
    text = f"вартість оренди - {_money(listing.price, listing.currency)}"
    if listing.area and listing.price / listing.area < _PER_METRE_BELOW.get(listing.currency, 0):
        text += " (ймовірно, за м²)"
    return text


def _place(listing: Listing) -> str:
    if listing.street:
        return ", ".join(filter(None, (listing.street, listing.house)))
    district = f"{listing.district} р-н, " if listing.district else ""
    return district + "вулиця не вказана"


def _floor(listing: Listing) -> str:
    if listing.floor is None:
        return "поверх не вказано"
    return f"{listing.floor}-й поверх" if listing.floor > 0 else "цокольний поверх"


def _power(listing: Listing) -> str:
    power = extract.power_kw(listing.text)
    if power is not None:
        return f"{_number(power)} кВт"
    return "потужність не вказана" + (" (є 380 В)" if extract.three_phase(listing.text) else "")


def render(listing: Listing, city_label: str, old_price: tuple[float, str] | None = None) -> str:
    change = ""
    if old_price:
        change = "🔄 Змінилася ціна, було: " + (_money(*old_price) if old_price[0] else "не вказана") + "\n"
    area = f"{_number(listing.area)} м.кв" if listing.area else "площа не вказана"
    facts = ", ".join((city_label, _place(listing), area, _floor(listing), _price(listing), _power(listing)))
    return f"{change}🏢 {facts}\n{listing.source} · {listing.url}"
