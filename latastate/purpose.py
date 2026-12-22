"""Tells storage and production space from premises where customers could come."""

import re

from .models import Listing

# What the sites themselves call such space.
_STORAGE_KINDS = {"склад", "контейнер", "ангар", "цех", "комора", "виробництво", "гараж", "паркінг", "паркомісце"}
_STORAGE = re.compile(
    r"(?<![а-яіїєґ])(?:контейнер|склад(?!ен|ов[аі] част)|гараж|комор[аиуі]\b|комір(?:к|чин|ок)|кладов|ангар|self.?storage"
    r"|виробниц|виробнич|производств|цех|паркомісц|машиномісц|бокс(?:и|ы|а|у|ів|ов)?\b)", re.I)
# Any of these in a title means the premises suit more than storage.
_BUSINESS = re.compile(
    r"магазин|секонд|торг[оіи]|маркет|шоу|show|салон|кафе|кав.?ярн|кофе|ресторан|піцер|\bбар\b|їдальн|аптек|оф[іи]с|office|послуг|услуг"
    r"|перукар|барбер|краси|клін[іи]к|клиник|медич|стомат|студ[іи]|фітнес|спорт|йог|пвз|відділенн"
    r"|вільн\w+ признач|свободн\w+ назнач|[уи]н[иі]версальн\w+ прим|різн\w+ вид|люб\w+ вид|будь-як\w+ вид|фасад|комерц|коммерч", re.I)
# "з паркомісцем", "є комора", "склад з офісом": an extra, not what the premises are for.
_EXTRA = re.compile(r"(?<!\w)(?:з|із|зі|с|є|есть|\+)\s+(?:паркомісц|машиномісц|комор|кладов|складом|складськ|гараж|офісом|офисом)\w*", re.I)
_STREET = re.compile(r"\w+ська\s+вул|(?:вулиц[яі]|вул\.?|ул\.|пров\.?|просп\.?)\s*[\w'’-]+", re.I)


def is_storage(listing: Listing) -> bool:
    """True for containers, storage units, garages, warehouses and workshops. When in doubt, False."""
    title = _EXTRA.sub("", _STREET.sub("", listing.title))  # "вул. Складська" says nothing about the premises
    kinds = {kind.strip().lower() for kind in listing.kind.split(",") if kind.strip()}
    if kinds and kinds <= _STORAGE_KINDS:
        return not _BUSINESS.search(title or listing.description[:200])  # some sites give no title
    return bool(_STORAGE.search(title)) and not _BUSINESS.search(title)
