"""Tells premises where a shop or a similar business could open from everything else on offer."""

import re

from .models import Listing

# What the sites themselves call space that isn't wanted.
_STORAGE_KINDS = {"склад", "контейнер", "ангар", "цех", "комора", "виробництво", "гараж", "паркінг", "паркомісце"}
_OFFICE_KINDS = {"офіс"}
_STORAGE = re.compile(
    r"(?<![а-яіїєґ])(?:контейнер|склад(?!ен|ов[аі] част)|гараж|комор[аиуі]\b|комір(?:к|чин|ок)|кладов|ангар|self.?storage"
    r"|виробниц|виробнич|производств|цех|паркомісц|машиномісц|(?:морозильн|холодильн)\w+ (?:\S+ )?камер|бокс(?:и|ы|а|у|ів|ов)?\b)", re.I)
_OFFICE = re.compile(r"оф[іи]с|office|коворк|coworking|regus", re.I)

_SHOP = (r"(?<!нтернет-)(?<!нтернет )магазин|секонд|торг[оіи]|маркет|шоу.?рум|show.?room|салон|кафе|кав.?ярн|кофейн|ресторан|піцер|пицц?ер|\bбар\b"
         r"|пекарн|аптек|перукар|парикмахер|барбер|клін[іи]к|клиник|стоматолог|фітнес|фитнес|спортзал|спорт\w* зал|пвз")
_ANY_USE = (r"вільн\w+ признач|свободн\w+ назнач|[уи]н[иі]версальн\w+ прим|торг\w+ (?:прим|помещ|площ)"
            r"|(?:різн|разн|люб|будь[ -]?як)\w+ вид|(?:під|под) (?:люб|будь[ -]?як)\w+ (?:бізнес|бизнес)")
# In a title, any of these means the premises suit more than an office or storage.
_TITLE_OFFER = re.compile(rf"{_SHOP}|{_ANY_USE}|фасад|комерц|коммерч|послуг|услуг|медич|студ[іи]|їдальн|столов|відділенн|(?:під|под) б[іи]знес|садок|садоч|серв[іи]с", re.I)
# A description names shops and cafés nearby too, so there they count only after "під", "для" and the like.
_TEXT_OFFER = re.compile(
    rf"{_ANY_USE}|(?:\b(?:під|для|под)\b|п[іо]д[іо]йд|підходит|подходит)(?:(?!пор[уя][чд]|рядом|навпроти)[^.!;\n]){{0,80}}?(?:{_SHOP})", re.I)

# "з паркомісцем", "є комора", "склад з офісом": an extra, not what the premises are for.
_EXTRA = re.compile(r"(?<!\w)(?:з|із|зі|с|є|есть|\+)\s+(?:паркомісц|машиномісц|комор|кладов|складом|складськ|гараж|офісом|офисом)\w*", re.I)
_STREET = re.compile(r"\w+ська\s+вул|(?:вулиц[яі]|вул\.?|ул\.|пров\.?|просп\.?|пл\.?|площ[аі]|м\.|метро)\s*[\w'’-]+", re.I)

# One chair, desk or room inside a business that is already working, or its hall by the hour.
_MASTER = (r"перукар|парикмахер|барбер|колорист|кератин|манік|маник|педик|нігт|бров|в[іи]заж|космет|масаж|массаж|лаш|ламі|шугар|перманент|тату"
           r"|майстр|мастер|б.юті|beauty|психолог|логопед|стомат|медичн|лікар|салон")
_RENT = r"(?:оренд\w*|аренд\w*|зда[мєю]\w*|сда[мею]\w*)"
_WORKPLACE = re.compile(
    rf"(?:робоч|рабоч)\w+ (?:місц|мест)|(?:крісл|кресл|кушетк)"
    rf"|(?:{_MASTER})\w*\W+(?:\w+\W+)?(?:місц|мест|столик)|\b(?:місц[еяь]|мест[оа])\W+(?:(?:для|під|в|у)\W+)?(?:\w+\W+)?(?:{_MASTER})"
    rf"|{_RENT}\W+(?:в оренду\W+|в аренду\W+)?(?:\w+\W+)?каб[іи]нет(?!н)|^\W*каб[іи]нет\w*\W+(?:\w+\W+)?(?:{_MASTER}|в оренду|в аренду)"
    rf"|погодинн|почасов", re.I)

# Sellers also put sales in the rental sections. "Офіс продажів" is a use, not a sale.
_SALE = re.compile(r"(?<!офіс )(?<!офис )(?<!відділ )(?<!отдел )(?<!центр )прода(?:ж(?!\w*\s+(?:мебл|аксес|товар))|м\b|[єюё]|ет)", re.I)
_RENTAL = re.compile(r"оренд|аренд|зда[мєю]|сда[мюеё]", re.I)
_SALE_PRICE_PER_METRE = {"UAH": 15000, "USD": 350, "EUR": 300}


def _is_sale(listing: Listing) -> bool:
    if _SALE.search(listing.title) and not _RENTAL.search(listing.title):
        return True
    # An ad may offer both, or mention a sale in passing. Then the price tells which of the two it is.
    per_metre = (listing.price or 0) / (listing.area or 100)
    if per_metre < _SALE_PRICE_PER_METRE.get(listing.currency, float("inf")):
        return False
    return bool(_SALE.search(listing.text) or not _RENTAL.search(listing.text))


def rejection(listing: Listing) -> str | None:
    """Why the ad isn't a rental where a shop could open, or None. When in doubt, None."""
    if _is_sale(listing):
        return "sale"
    if _WORKPLACE.search(listing.title) and not re.search(r"\d\s+(?:робоч|рабоч)", listing.title):
        return "workplace"
    title = _STREET.sub("", listing.title)  # "вул. Складська" says nothing about the premises
    kinds = {kind.strip().lower() for kind in listing.kind.split(",") if kind.strip()}
    main = _EXTRA.sub("", title)
    storage = bool(kinds and kinds <= _STORAGE_KINDS or _STORAGE.search(main))
    # Sellers also put other premises in a site's office section, so the ad has to speak of one as well.
    in_office_section = kinds and kinds <= _OFFICE_KINDS | _STORAGE_KINDS and re.search(rf"{_OFFICE.pattern}|каб[іи]нет", listing.text, re.I)
    # Some sites give no title. Agents there tick every kind of premises, but open the text with what it is.
    lead = title or _STREET.sub("", listing.description)[:150]
    office = bool(in_office_section or _OFFICE.search(main or lead))
    if not (storage or office):
        return None
    if _TITLE_OFFER.search(lead):
        return None
    if not (storage and _STORAGE.search(main)) and _TEXT_OFFER.search(listing.description):
        return None
    return "storage" if storage else "office"
