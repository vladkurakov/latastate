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

# What a title has to offer for premises to be more than an office: customers walking in to buy.
_RETAIL = re.compile(
    r"(?<!нтернет-)(?<!нтернет )магаз[іиу]н|торг[оіи]|маркет|шоу.?рум|show.?room|бутик|аптек|кафе|кав.?ярн|кофейн|ресторан|піцер|пицц?ер"
    r"|\bбар\b|пекарн|секонд|в[іи]трин|пвз|пункт\w* видач|street.?retail|р[іи]тейл", re.I)
# "Здається просторий офіс", but not "здається приміщення під офіс".
_OFFICE_OFFER = re.compile(rf"(?:оренд|аренд|зда[мєю]|сда[мюеё])\w*\s+(?:(?!під|под|для|або|чи)[\w'’ʼ]+\s+){{0,4}}?(?!під|под|для)(?:{_OFFICE.pattern})", re.I)
# Signs that premises are fitted out as an office, a clinic or a salon. A plain renovation isn't one.
_NUMBER = r"(?:\d+|дв[аі]|два|три|чотири|п.?ять|шість|декільк\w+|кільк\w+|нескольк\w+|четыре|пять|шесть)"
_FITTINGS = [re.compile(pattern, re.I) for pattern in (
    r"(?<!без )(?<!під )(?<!магазин )(?<!салон )(?:мебл(?:і|ями(?! (?:та|або|і|чи) без)|ів|ьован)|мебел(?:ь|ью|и)\b|меблир)",
    rf"{_NUMBER}[- ](?:х |ти )?(?:\w+ ){{0,2}}каб[іи]нет|каб[іи]нетн\w+ (?:систем|планув|планир)|окрем\w+ каб[іи]нет|отдельн\w+ каб[іи]нет|каб[іи]нет\w* (?:кер[іи]вник|директор|руковод)|зал\w*\s*\+\s*каб[іи]нет",
    r"рецеп|ресепш|reception",
    r"переговорн|конференц",
    r"робочих місць|рабочих мест|робоч\w+ прост[іо]р",
    r"оф[іи]сн\w+ (?:ремонт|меб|центр)|(?:сучасн|просторн|св[іе]тл|готов)\w+ оф[іи]с",
    r"(?:в|у|на територ\w+) (?:\w+ )?(?:б[іи]знес.?центр|бц\b)",
)]
# Garages for cars, kitchens and server rooms are built for one use too.
_BUILT_FOR_ONE_USE = re.compile(r"(?<!під )(?<!под )(?<!або )(?<!, )(?:\bСТО\b|автомий|автомойк|пищеблок|харчоблок|профес\w+ кухн|кухн\w+ професійн)|серверн", re.I)
_KINDERGARTEN = re.compile(r"(?:^|приватн\w+ |готов\w+ |діюч\w+ )дит\w+ сад", re.I)

# "з паркомісцем", "є комора", "склад з офісом": an extra, not what the premises are for.
_EXTRA = re.compile(r"(?<!\w)(?:з|із|зі|с|є|есть|\+)\s+(?:паркомісц|машиномісц|комор|кладов|складом|складськ|гараж|офісом|офисом)\w*", re.I)
_STREET = re.compile(r"\w+ська\s+вул|(?:вулиц[яі]|вул\.?|ул\.|пров\.?|просп\.?|пл\.?|площ[аі]|м\.|метро)\s*[\w'’-]+", re.I)

# One chair, desk or room inside a business that is already working, or its hall by the hour.
_MASTER = (r"перукар|парикмахер|барбер|колорист|кератин|манік|маник|педик|нігт|бров|в[іи]заж|космет|масаж|массаж|лаш|ламі|шугар|перманент|тату"
           r"|майстр|мастер|б.юті|beauty|психолог|логопед|стомат|медичн|лікар|салон")
_RENT = r"(?:оренд\w*|аренд\w*|зда[мєю]\w*|сда[мею]\w*)"

# A whole salon, clinic, sauna or kindergarten on offer, equipped as one. "Приміщення під салон" is only a suggestion.
_READY_SALON = re.compile(
    rf"(?:{_RENT}|готов\w*|діюч\w*|працююч\w*|обладнан\w*|действующ\w*)\W+(?:(?!під|под|для)[\w'’ʼ]+\W+){{0,2}}?(?!під|под|для)"
    r"(?:салон\w* крас|саун|дит\w+ сад|садоч|тренажерн\w+ зал|хостел|готел|стоматолог|клін[іи]к|клиник|барбершоп|перукарн|парикмахерск|beauty|б.юті|медичн\w+ центр)", re.I)

_WORKPLACE = re.compile(
    rf"(?:робоч|рабоч)\w+ (?:місц|мест)|(?:крісл|кресл|кушетк)"
    rf"|(?:{_MASTER})\w*\W+(?:\w+\W+)?(?:місц|мест|столик)|\b(?:місц[еяь]|мест[оа])\W+(?:(?:для|під|в|у)\W+)?(?:\w+\W+)?(?:{_MASTER})"
    rf"|{_RENT}\W+(?:в оренду\W+|в аренду\W+)?(?:\w+\W+)?каб[іи]нет(?!н)|^\W*каб[іи]нет\w*\W+(?:\w+\W+)?(?:{_MASTER}|в оренду|в аренду)"
    rf"|погодинн|почасов", re.I)

# Many such ads have a harmless title, "Аренда в Салоне красоты", and only the text says what is on offer.
_PERSON = (r"(?:перукар(?!н|сь)|парикмахер(?!с)|барбер(?!ш)|майст(?:р|ер\b|ер[аи]\b)|мастер(?!с)|косметолог(?![іи])|мас+ажист|бровист|в[іи]зажист"
           r"|колорист|лешмейкер|тату.?майст|психолог|стоматолог(?![іи]))")
_SALON = r"(?:салон|клін[іи]ц|клиник|перукарн|парикмахерск|барбершоп|студії|студии|спорт\w*клуб|фітнес.?клуб)"
_PLACE_INSIDE = re.compile(
    rf"{_RENT}(?:(?!\d|\b(?:з|із|зі|с|со)\b)[^.!?,\n]){{0,40}}?(?:(?:робоч|рабоч)\w+ (?:місц|мест)|(?:перукар|парикмахер)\w+ (?:крісл|кресл|місц|мест)"
    rf"|(?:крісл|кресл|кушетк|місц|мест)\w*\W+(?:(?:для|під|под)\W+)?{_PERSON})"
    rf"|{_RENT}\W+(?:[\w'’ʼ]+\W+){{0,4}}?каб[іи]нет\w*\W+(?:(?:для|під|под)\W+(?:\w+\W+)?{_PERSON}|{_PERSON}|(?:в|у)\W+(?:\w+\W+)?{_SALON})", re.I)
_INSIDE_TITLE = re.compile(
    rf"(?:шука|запрош|приглаш|ищ[уе]|оренд|аренд|зда[мєю]|сда[мюеё])\w*\W+(?:[\w'’ʼ]+\W+){{0,2}}?{_PERSON}"
    rf"|{_RENT}\W+(?:\w+\W+)?(?:в|у)\W+(?:\w+\W+){{0,2}}?{_SALON}", re.I)

# Prices by the hour, day or shift. Monthly rents are far higher, unless the price is per square metre.
_BY_THE_HOUR = re.compile(
    r"\d\s*(?:грн|₴|uah)\.?\s*(?:/|за|на|в)?\s*(?:1\s*)?(?:год|час\b|день|доб|сутк|змін|смен)|(?<!паркування )(?<!парковка )(?:погодин|почасов)"
    r"|(?<!без )(?:подобов|посуточн)|по.?змінн|по.?сменн", re.I)
_EVENT_TITLE = re.compile(r"де?нь? народж|дн[яі] народж|день рожд|вечір(?:к|ок)|вечеринк|(?:для|під) (?:ваш\w* |проведення )?зах[оі]д|(?:оренд|аренд)\w* (?:\w+ )?зал|спорт\w* зал", re.I)
_SHOP_TITLE = re.compile(r"магазин|торг|маркет|кафе", re.I)
_MONTHLY_FROM = {"UAH": 3000, "USD": 70, "EUR": 60}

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


def _is_workplace(listing: Listing) -> bool:
    if _WORKPLACE.search(listing.title) and not re.search(r"\d\s+(?:робоч|рабоч)", listing.title):
        return True
    if _INSIDE_TITLE.search(listing.title) or _PLACE_INSIDE.search(listing.text):
        return True
    if not 0 < (listing.price or 0) < _MONTHLY_FROM.get(listing.currency, 0):
        return False
    return bool(_BY_THE_HOUR.search(listing.text) or re.search(r"під ваш\w* зах[оі]д", listing.text, re.I)
                or _EVENT_TITLE.search(listing.title) and not _SHOP_TITLE.search(listing.title))


def rejection(listing: Listing) -> str | None:
    """Why the ad isn't a rental where a shop could open, or None. When in doubt, None."""
    if _is_sale(listing):
        return "sale"
    if _is_workplace(listing):
        return "workplace"
    if not listing.text.strip() and listing.kind.strip().lower() in _OFFICE_KINDS:
        return "office"  # some agents write nothing at all
    title = _STREET.sub("", listing.title)  # "вул. Складська" says nothing about the premises
    kinds = {kind.strip().lower() for kind in listing.kind.split(",") if kind.strip()}
    main = _EXTRA.sub("", title)
    storage = bool(kinds and kinds <= _STORAGE_KINDS or _STORAGE.search(main))
    # Sellers also put other premises in a site's office section, so the ad has to speak of one as well.
    in_office_section = kinds and kinds <= _OFFICE_KINDS | _STORAGE_KINDS and re.search(rf"{_OFFICE.pattern}|каб[іи]нет", listing.text, re.I)
    # Some sites give no title. Agents there tick every kind of premises, but open the text with what it is.
    lead = title or _STREET.sub("", listing.description)[:150]
    retail = _RETAIL.search(lead)
    fittings = sum(bool(sign.search(listing.text)) for sign in _FITTINGS)
    if storage and not _TITLE_OFFER.search(lead) and (_STORAGE.search(main) or not _TEXT_OFFER.search(listing.description)):
        return "storage"
    is_office = _OFFICE_OFFER.search(lead) or _OFFICE_OFFER.search(listing.description[:200]) or re.match(r"\W*(?:під|под) оф[іи]с", listing.description, re.I)
    if (is_office or _OFFICE.search(main or lead)) and (not retail or fittings >= (1 if re.match(r"\W*оф[іи]с", lead, re.I) else 2)):
        # An empty unit for any use, or on the street front, may name an office among its uses.
        if is_office or fittings or not re.search(rf"фасад|{_ANY_USE}", lead, re.I):
            return "office"
    street_front = re.search(r"фасад", lead, re.I)
    if in_office_section and not retail and (fittings >= (2 if street_front else 1) or not (_TITLE_OFFER.search(lead) or _TEXT_OFFER.search(listing.description))):
        return "office"
    if (_READY_SALON.search(lead) or _BUILT_FOR_ONE_USE.search(lead) or _KINDERGARTEN.search(listing.title)) and not retail:
        return "fitted out"
    if fittings >= (3 if retail or street_front else 2):
        return "fitted out"
    return None
