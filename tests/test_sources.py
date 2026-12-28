"""LUN, BON and Domik readers, on small pages shaped like the real ones."""

import html
import json
from datetime import datetime, timedelta, timezone

import pytest

from latastate.sources import SourceError, Window, bon, domik, lun
from latastate.sources.web import PageGone

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
WINDOW = Window(NOW - timedelta(days=1), lambda ad: ad.id in ("3", "7"), lambda ad: ad.id == "3")


def lun_page(*ads, tail=""):
    data = 'a:["$",{"offers":' + json.dumps(list(ads), ensure_ascii=False, separators=(",", ":")) + "}]" + tail
    half = len(data) // 2  # the site cuts its data at arbitrary points
    return "".join(f"<script>self.__next_f.push([1,{json.dumps(part)}])</script>" for part in (data[:half], data[half:]))


def lun_ad(**fields):
    return {"id": 1, "urlRaw": "https://rieltor.ua/1/", "insertTime": "2026-12-22T09:05:10", "price": 1500, "currency": "usd",
            "areaTotal": 175, "floor": None, "header": "Ділова вул. (Димитрова), 2", "text": "Перший поверх, 30 кВт",
            "site": {"displayName": "rieltor.ua"},
            "geoEntities": [{"type": "city", "name": "Київ"}, {"type": "district", "name": "Печерський"}], **fields}


def test_lun():
    [ad] = lun.parse_page(lun_page(lun_ad()))
    assert (ad.source, ad.url, ad.city, ad.street, ad.house) == ("Rieltor", "https://rieltor.ua/1/", "Київ", "вул. Ділова", "2")
    assert (ad.area, ad.floor, ad.price, ad.currency) == (175, 1, 1500, "USD")
    assert ad.created == datetime(2026, 12, 22, 9, 5, 10, tzinfo=timezone.utc)


def test_lun_long_text_is_stored_apart():
    text = "Приміщення на другому поверсі"
    [ad] = lun.parse_page(lun_page(lun_ad(text="$6a"), tail=f"6a:T{len(text.encode()):x},{text}6b:[1]"))
    assert ad.description == text and ad.floor == 2


def test_lun_long_text_right_after_a_digit():
    first, second = "Оренда 2026", "Магазин"
    tail = "".join(f"{key}:T{len(text.encode()):x},{text}" for key, text in (("6a", first), ("6b", second)))
    ads = lun.parse_page(lun_page(lun_ad(text="$6a"), lun_ad(id=2, text="$6b"), tail=tail))
    assert [ad.description for ad in ads] == [first, second]


def test_lun_keeps_only_the_city_asked_for():
    page = lun_page(lun_ad(), lun_ad(id=2, geoEntities=[{"type": "city", "name": "Чайки"}]))
    assert [ad.id for ad in lun.fetch({"name": "Київ", "lun": ["commercial"]}, WINDOW, lambda url: page)] == ["1"]


def bon_card(id, title, date, city="Київ", price='30 800 <span class="m-currency">грн.</span>'):
    return f'''<div class="msg-one "><div data-id="{id}"></div><p class="m-price"><span class="m-price-current"><span class="m-price-wrap">
        {price} </span></span></p> <p><a href="/obyavlenie/{id}" class="m-title"> {title} </a></p>
        <ul><li class="m-region"><div class="a-686">{city}</div></li><li class="m-date">{date}</li></ul></div>'''


def test_bon():
    pages = {
        "https://bon.ua/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kiev": "".join([
            bon_card(1, "офісне приміщення Київ, Дарницький, Дніпровська 26ж", "22.12.2026"),
            bon_card(2, "Здам магазин", "21.12.2026", price="1 200 $"),
            bon_card(3, "Вже надіслане", "21.12.2026"),
            bon_card(4, "Старе", "01.12.2026"),
            bon_card(5, "Інше місто", "22.12.2026", city="Вишгород"),
            bon_card(6, "Щойно зняли", "22.12.2026"),
            '<a href="/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kiev/page/2">2</a>']),
        "https://bon.ua/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kiev/page/2": bon_card(7, "Нова ціна", "01.12.2026"),
        "https://bon.ua/obyavlenie/7": '<div class="card-description">площа 90 м2</div>',
        "https://bon.ua/obyavlenie/1": '<div class="card-description"> Офіс 140 кв.м.<br>На першому поверсі </div>',
        "https://bon.ua/obyavlenie/2": '<div class="card-description">вул. Тестова, 5, площа 60 м2</div>',
    }

    def get(url):
        if url not in pages:
            assert url.endswith("/6")  # nothing is fetched for posted, old or foreign ads
            raise PageGone("HTTP 410")
        return pages[url]

    ads = list(bon.fetch({"name": "Київ", "bon": "kiev"}, WINDOW, get))
    assert [ad.id for ad in ads] == ["1", "2", "3", "7"] and ads[3].area == 90
    first, second = ads[:2]
    assert (first.district, first.street, first.house, first.area, first.floor) == ("Дарницький", "Дніпровська", "26ж", 140, 1)
    assert (first.price, first.currency) == (30800, "UAH")
    assert (second.street, second.house, second.area, second.price, second.currency) == ("вул. Тестова", "5", 60, 1200, "USD")


def test_bon_reads_every_page_the_first_time():
    base = "https://bon.ua/nedvizhimost/arenda-komercheskoy-nedvizhimosti/kiev"
    pages = {base: bon_card(1, "Магазин", "22.12.2026") + '<a href="/x/kiev/page/2">', base + "/page/2": bon_card(2, "Склад", "01.02.2024", price="")}

    def get(url):
        return pages.get(url, '<div class="card-description">Опис</div>')

    ads = list(bon.fetch({"name": "Київ", "bon": "kiev"}, Window(None, lambda ad: False, lambda ad: False), get))
    assert [(ad.id, ad.price) for ad in ads] == [("1", 30800), ("2", None)]


@pytest.mark.parametrize("text, price", [("679.5 грн.", 679.5), ("7 474,5 грн.", 7474.5), ("327 152.4 грн.", 327152.4), ("56,000 грн.", 56000)])
def test_bon_price_with_a_fraction(text, price):
    [ad] = bon.parse_page(bon_card(1, "Магазин", "22.12.2026", price=text))
    assert ad.price == price


def domik_page(count, *ads):
    data = '{"other":1,"listData":' + json.dumps({"count": count, "data": ads}, ensure_ascii=False) + "}"
    return f'<script id="__preloadString" data-json="{html.escape(data)}"></script>'


def domik_ad(id, path, params="1 поверх із 15"):
    return {"id": id, "location_path": path, "header": None, "public_info": "<p>Фасад\nсвітло 40 кВт</p>", "url": f"/uk/x-id{id}.html",
            "price": {"mainPrice": 100000, "name_standart": "UAH"}, "paramsText": [params],
            "paramsShortText": "Приміщення вільного призначення, 78.5 м²", "date_add": "2026-12-19T12:25:18+02:00"}


def test_domik_reads_every_page():
    base = "https://domik.ua/uk/znyati-ofis-kiyivska-obl"
    pages = {
        base: domik_page(4, domik_ad(1, "Київ, Драгоманова вул., 44А"), domik_ad(2, "Бучанський район, смт Ворзель, Франка вул.")),
        base + "/page-2": domik_page(4, domik_ad(3, "Бориспільський район, м. Бориспіль, Нова вул., 3", "Цоколь із 10"),
                                     domik_ad(4, "Вишгородський район, м. Вишгород")),
    }
    ads = list(domik.fetch("ofis", "kiyivska-obl", {"Київ", "Ворзель", "Бориспіль"}, WINDOW, pages.__getitem__))
    assert [(ad.city, ad.street, ad.house, ad.floor) for ad in ads] == [
        ("Київ", "вул. Драгоманова", "44А", 1), ("Ворзель", "вул. Франка", None, 1), ("Бориспіль", "вул. Нова", "3", 0)]
    assert (ads[0].area, ads[0].url) == (78.5, "https://domik.ua/uk/x-id1.html")


def test_domik_category_without_ads():
    def get(url):
        raise PageGone("HTTP 404")
    assert list(domik.fetch("ofis", "kiyivska-obl", {"Київ"}, WINDOW, get)) == []


@pytest.mark.parametrize("site", [lun, bon, domik])
def test_layout_change_is_reported(site):
    with pytest.raises(SourceError):
        site.parse_page("<html>Just a moment...</html>")


def test_domik_marks_ads_from_its_warehouse_category():
    page = domik_page(1, domik_ad(1, "Київ, Драгоманова вул., 44А"))
    assert [ad.kind for ad in domik.fetch("sklad", "kiyivska-obl", {"Київ"}, WINDOW, lambda url: page)] == ["склад"]


def test_bon_skips_a_posted_ad_whose_page_fails():
    def get(url):
        if url.endswith(("/3", "/7")):
            raise SourceError("timed out")
        return bon_card(3, "Магазин", "22.12.2026") + bon_card(7, "Кафе", "22.12.2026")
    window = Window(None, lambda ad: ad.id != "9", lambda ad: False)
    assert list(bon.fetch({"name": "Київ", "bon": "kiev"}, window, get)) == []
    with pytest.raises(SourceError):
        list(bon.fetch({"name": "Київ", "bon": "kiev"}, Window(None, lambda ad: False, lambda ad: False), get))


def test_a_city_outside_the_kyiv_region():
    lviv = {"name": "Львів", "lun_region": "lviv", "lun": ["commercial"], "domik": "lvivska-obl"}
    asked = []

    def get(url):
        asked.append(url)
        if "lun.ua" in url:
            return lun_page(lun_ad(geoEntities=[{"type": "city", "name": "Львів"}]))
        return domik_page(2, domik_ad(1, "Львів, Наукова вул., 7"), domik_ad(2, "Львівський район, м. Винники"))

    assert [ad.city for ad in lun.fetch(lviv, WINDOW, get)] == ["Львів"]
    checks = domik.checks({"cities": [{"name": "Київ"}, lviv]})
    names = [check.name for check in checks]
    assert "Domik офіси" in names and "Domik Львів, офіси" in names and len(set(names)) == len(names)
    office = checks[names.index("Domik Львів, офіси")]
    assert [ad.id for ad in office.read.func(*office.read.args, WINDOW, get)] == ["1"]
    assert asked == ["https://lun.ua/rent/lviv/commercial", "https://domik.ua/uk/znyati-ofis-lvivska-obl"]
