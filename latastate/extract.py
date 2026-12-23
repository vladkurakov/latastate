"""Reads power, floor and address out of free Ukrainian or Russian ad text."""

import re

_KW = re.compile(r"(\d+(?:[.,]\d+)?)\s*-?\s*(?:квт|kwt|kw|kvt)(?!\s*[*·/.-]?\s*(?:год|час|ч\b|h\b)|\s*/\s*(?:м|кв))", re.I)
# Appliances whose own rating is not the power supplied to the premises.
_APPLIANCE = re.compile(r"котел|котл|генератор|кондиц|інвертор|инвертор|обігрів|обогрев|бойлер|сонячн|солнечн|батаре|акумул|аккумул|ибп|дбж", re.I)
_THREE_PHASE = re.compile(r"\b380\b|(?:3|три|трьох|трех|трёх)\s*-?\s*фаз", re.I)


def power_kw(text: str) -> float | None:
    """The highest power stated for the premises, or None if the ad doesn't say."""
    found = []
    for m in _KW.finditer(text):
        clause = re.split(r"[,;.!\n]\s", text[max(0, m.start() - 40):m.start()])[-1]
        if not _APPLIANCE.search(clause):
            found.append(float(m[1].replace(",", ".")))
    return max(found, default=None)


def three_phase(text: str) -> bool:
    return bool(_THREE_PHASE.search(text))


_BASEMENT = re.compile(r"цокол|підвал|подвал", re.I)
# "2 поверх", "на 1-му поверсі", "1й этаж"; not "9 поверхів" or "5-поверховий".
_FLOOR = re.compile(r"(?<![\d/.,])(\d{1,2})\s*-?\s*(?:й|ий|му|ому|м|ом|го|ый|і)?\s*(?:поверх|поверсі|поверсу|поверху|этаж|этаже)\b", re.I)
# "1-6 этаж", "з 1 по 5 поверх", "1, 2 поверх": the first number.
_FLOOR_RANGE = re.compile(r"(?<![\d/.,])(\d)\s*(?:-?й)?\s*(?:,|-|–|та|і|и|по)\s*\d{1,2}\s*-?\s*(?:й|му|ому|м|ом)?\s*(?:пов|этаж)", re.I)
_BASEMENT_FLOOR = re.compile(r"(?:цокол|підвал|подвал)\w*\s+(?:поверх|поверсі|этаж|приміщ|помещ)|(?:поверх|этаж)\s*[:–—-]?\s*(?:цокол|підвал|подвал)", re.I)
# "Поверх: 3-й", "этаж 2 из 5", "2/5 поверх"
_LABELLED_FLOOR = re.compile(
    r"\b(?:поверх|этаж)(?:\s*[:–—-]\s*|\s+)(\d{1,2})(?!\d|[.,]\d|\s*(?:кв|м\b|м2|м²|каб|кім|ком|\$|грн|хв|мин|-?\s*(?:й\s*)?(?:пов|эт)))"
    r"|(?<![\d/.,])(\d{1,2})\s*/\s*\d{1,2}\s*-?\s*(?:й|ти)?\s*(?:пов\b|пов\.|поверх|эт\b|эт\.|этаж)", re.I)
# "Поверх: 8" is about the premises, whatever else the text says about shops on the ground floor.
_FLOOR_FIELD = re.compile(r"\b(?:поверх|этаж)\s*:\s*(?:(\d{1,2})(?!\d|[.,]\d|\s*-?\s*пов|\s*(?:кв|м\b|м\.|м2|м²))|(?:перш|перв))", re.I)
_FLOOR_WORDS = [
    (re.compile(r"\b(?:перш|перв)\w{1,3}\s+(?:поверх|поверсі|поверху|этаж|этаже)\b", re.I), 1),
    (re.compile(r"\b(?:друг|втор)\w{1,3}\s+(?:поверх|поверсі|поверху|этаж|этаже)\b", re.I), 2),
    (re.compile(r"\b(?:трет)\w{1,4}\s+(?:поверх|поверсі|поверху|этаж|этаже)\b", re.I), 3),
]


def floor(text: str) -> int | None:
    """The lowest floor mentioned (0 for a basement), or None if the ad doesn't say."""
    fields = [int(m[1] or 1) for m in _FLOOR_FIELD.finditer(text)]
    if fields:
        return min(fields)
    floors = [int(m[1]) for m in _FLOOR.finditer(text)]
    floors += [int(m[1] or m[2]) for m in _LABELLED_FLOOR.finditer(text)]
    floors += [int(m[1]) for m in _FLOOR_RANGE.finditer(text)]
    floors += [0] * bool(_BASEMENT_FLOOR.search(text))
    floors += [n for rx, n in _FLOOR_WORDS if rx.search(text)]
    if floors:
        return min(floors)
    return 0 if _BASEMENT.search(text) else None


_CAP = r"[А-ЯІЇЄҐ][а-яіїєґё'’ʼ]+(?:-[А-ЯІЇЄҐа-яіїєґ][а-яіїєґё'’ʼ]+)?"
_HOUSE = r"(?:\s*,?\s*(?:буд\.?|дом|д\.|№)?\s*(\d{1,3}(?:/\d{1,3})?(?:\s?-?[а-гА-Г](?![а-яіїєґ]))?)(?![\d.,]*\s*(?:м\b|м2|м²|кв|пов|этаж|грн|\$|хв|мин|й\b|-й)))?"
_KINDS = [
    (r"вулиц[яію]|вул\.?|улиц[аеы]|ул\.?", "вул."),
    (r"проспект[іу]?|просп\.?|пр-т\.?", "просп."),
    (r"бульвар[іу]?|бульв\.?|бул\.|б-р\.?", "бул."),
    (r"провулок|провулку|пров\.?|переулок|пер\.", "пров."),
    (r"площ[аі]|пл\.", "пл."),
    (r"набережн[аій]+|наб\.", "наб."),
]
_PREFIXED = [
    (re.compile(rf"(?<![\w-])(?i:{kind})\s*((?:[А-ЯІЇЄҐ]\.\s?)?{_CAP}(?:[ \t]{_CAP}){{0,2}}){_HOUSE}"), label)
    for kind, label in _KINDS
]
# "Рейтарська, 9": a street-like adjective needs a house number to count.
_BARE = re.compile(rf"(?<![\w-])([А-ЯІЇЄҐ][а-яіїєґ'’ʼ-]+(?:ська|цька|зька|ская|цкая)){_HOUSE}")


def _nominative(street: str) -> str:
    """"на вул. Рейтарській" -> "Рейтарська"."""
    return re.sub(r"(ськ|цьк|зьк|н)ій$", r"\1а", street)


_AREA = r"(\d{1,3}(?:[ \u00a0]\d{3})+|\d+)(?:[.,](\d+))?\s*(?:м2|м²|м\s2\b|м\.?\s?кв|кв\.?\s?м)"
_LABELLED_AREA = re.compile(r"площ\w*[^\d\n]{0,25}" + _AREA, re.I)
_ANY_AREA = re.compile(r"(?<![\d.,])" + _AREA, re.I)


def area(text: str) -> float | None:
    """The first area the ad gives, preferring one called an area ("площа")."""
    m = _LABELLED_AREA.search(text) or _ANY_AREA.search(text)
    if not m:
        return None
    whole = "".join(m[1].split())
    return float(f"{whole}.{m[2] or 0}")


_TITLE_AREAS = re.compile(r"(?<![\d.,/])((?:\d+(?:[.,]\d+)?\s*(?:-|–|або|или|та|і|и|до|\+|/)\s*)*)" + _AREA, re.I)
_AT_LEAST = re.compile(r"(?:від|от)\s*$", re.I)


def title_areas(title: str) -> list[float]:
    """Every size a title gives, or nothing if it only gives a minimum ("від 45 м²")."""
    sizes = []
    for m in _TITLE_AREAS.finditer(title):
        if _AT_LEAST.search(title[:m.start()]) and not m[1]:
            return []
        if re.search(r"(?:за|/)\s*$", title[:m.start()]):
            continue  # "500 грн за 1 м²"
        sizes += [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", m[1])]
        sizes.append(float("".join(m[2].split()) + "." + (m[3] or "0")))
        if re.search(r"\s", m[2]):  # "вул. Ботанічна 14 160 м²": a house number and 160, or 14 160?
            sizes.append(float(m[2].split()[-1]))
    return sizes


_KIND_LAST = [(re.compile(rf"\s+(?i:{kind})$"), label) for kind, label in _KINDS]


def listed_address(text: str) -> tuple[str | None, str | None]:
    """Splits "Ділова вул. (Димитрова), 2", the way LUN and Domik write addresses."""
    street, _, rest = re.sub(r"\s*\([^)]*\)", "", text).partition(",")
    street = re.sub(r"^вулиця\s+", "вул. ", street.strip())
    for rx, label in _KIND_LAST:
        if rx.search(street):
            street = f"{label} {rx.sub('', street)}"
            break
    house = re.match(r"\s*(\d+\s?-?[а-яіїєґА-ЯІЇЄҐ]?(?:/\d+)?)(?![а-яіїєґА-ЯІЇЄҐ\d])", rest)
    return street or None, house[1] if house else None


def address(text: str) -> tuple[str | None, str | None]:
    """(street, house number); either may be None."""
    best = None
    for rx, label in _PREFIXED:
        for m in rx.finditer(text):
            if best is None or (m[2] and not best[1]):
                name = _nominative(m[1]) if label == "вул." else m[1]
                best = (f"{label} {name}", m[2])
    if best and best[1]:
        return best
    for m in _BARE.finditer(text):
        if m[2]:
            return f"вул. {m[1]}", m[2]
    return best or (None, None)
