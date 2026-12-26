import json
import re
import sqlite3
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from latastate import filter_check, filters, message, monitor, telegram
from latastate.models import Listing
from latastate.sources import Check, SourceError, Window, domria, olx
from latastate.store import Store

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
SETTINGS = tomllib.loads((Path(__file__).parent.parent / "settings.toml").read_text(encoding="utf-8"))



def NEVER(listing):
    return False


def listing(id="1", **fields):
    return Listing(**{"source": "OLX", "id": id, "url": f"https://olx/{id}", "city": "Київ", "title": "Оренда",
                      "area": 75, "floor": 1, "price": 60000, "created": NOW, **fields})


def ad(id=1, city="Київ", params=(("floor", "1"), ("total_area", "130"))):
    return {"id": id, "title": "Оренда,  Видубичі", "description": "Світло 30 кВт<br />вул. Тестова, 5", "url": f"https://olx/{id}",
            "createdTime": "2026-12-22T11:00:00+02:00", 
            "params": [{"key": k, "normalizedValue": v} for k, v in params],
            "price": {"regularPrice": {"value": 60000, "currencyCode": "UAH"}},
            "location": {"cityName": city, "pathName": f"Київська область, {city}, Печерський"}}


def page(ads, total_pages=1, results=3):
    state = json.dumps({"listing": {"listing": {"ads": ads, "totalPages": total_pages, "visibleElements": results}}})
    return f"<script>window.__PRERENDERED_STATE__= {json.dumps(state)};</script>"


@pytest.fixture
def world():
    """A monitor with a fake site and a fake group."""
    class World:
        fail_after = None

        def send(self, text):
            if len(self.posts) == self.fail_after:
                raise telegram.TelegramError("sendMessage: timed out")
            self.posts.append(text)
            return len(self.posts)

        def run(self, now=NOW):
            def read(window):
                self.windows.append(window)
                if isinstance(self.site, Exception):
                    raise self.site
                return self.site
            checks = [Check("OLX", "Київ", read), *self.more]
            return monitor.run(SETTINGS, checks, self.store, now, self.send, log=lambda *_: None)

    result = World()
    result.site, result.posts, result.windows, result.more = [], [], [], []
    result.store = Store(":memory:")
    return result


def test_everything_is_posted_once(world):
    world.site = [listing("1", created=NOW - timedelta(days=900)), listing("2"), listing("3", floor=5)]
    assert world.run()
    assert len(world.posts) == 2 and world.windows[0].since is None
    world.site = [listing("1"), listing("2"), listing("4")]
    world.run()
    world.run()
    assert len(world.posts) == 3 and "https://olx/4" in world.posts[2]


def test_an_ad_that_starts_to_match_later_is_posted(world):
    world.site = [listing("1", floor=5)]
    world.run()
    world.site = [listing("1", floor=1)]
    world.run()
    assert len(world.posts) == 1


def test_only_what_telegram_accepted_counts_as_posted(world):
    world.site = [listing(str(i)) for i in range(5)]
    world.fail_after = 2
    with pytest.raises(telegram.TelegramError):
        world.run()
    world.fail_after = None
    world.run()
    assert world.windows[1].since is None
    assert [post.split("/")[-1] for post in world.posts] == ["0", "1", "2", "3", "4"]


def test_one_property_on_two_sites_is_posted_once(world):
    lun = [listing("9", source="Rieltor")]
    world.site, world.more = [listing("1")], [Check("LUN", "Київ", lambda window: lun)]
    world.run()
    assert len(world.posts) == 2
    world.site.append(listing("2", street="вул. Тестова", house="21Б"))
    lun.append(listing("10", source="Rieltor", street="Тестова", house="21-б", area=75.3))
    world.run()
    assert len(world.posts) == 3


def test_a_new_price_is_posted_with_the_old_one(world):
    world.site = [listing("1", price=60000), listing("2", price=None)]
    world.run()
    world.site = [listing("1", price=60900), listing("2", price=None)]  # a rate-sized drift
    world.run()
    assert len(world.posts) == 2
    world.site = [listing("1", price=50000), listing("2", price=900, currency="USD")]
    world.run()
    world.run()
    assert len(world.posts) == 4
    assert "було: 60 000 грн\n" in world.posts[2] and "вартість оренди - 50 000 грн" in world.posts[2]
    assert "було: не вказана\n" in world.posts[3]


def test_a_new_price_on_an_ad_that_no_longer_matches_is_not_posted(world):
    world.site = [listing("1")]
    world.run()
    world.site = [listing("1", price=90000, floor=5)]
    world.run()
    assert len(world.posts) == 1


def test_ads_posted_before_prices_were_remembered(tmp_path, world):
    path = str(tmp_path / "old.sqlite3")
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE posted (source TEXT, id TEXT, property_key TEXT, at TEXT, PRIMARY KEY (source, id))")
    old.execute("INSERT INTO posted VALUES ('OLX', '1', NULL, '2026-12-22')")
    old.commit()
    old.close()
    world.store, world.site = Store(path), [listing("1", price=60000)]
    world.run()
    assert world.posts == []
    world.site = [listing("1", price=70000)]
    world.run()
    assert len(world.posts) == 1


def test_a_check_is_due_once_after_each_check_hour(world):
    hours, at = [9, 12, 15], lambda hour, minute=0: NOW.replace(hour=hour, minute=minute)
    world.site = [listing("1")]
    assert not monitor.is_due(world.store, hours, at(8))
    assert monitor.is_due(world.store, hours, at(9, 3))
    world.run(at(9, 3))
    assert not monitor.is_due(world.store, hours, at(11, 59))
    assert monitor.is_due(world.store, hours, at(14, 50))
    assert monitor.is_due(world.store, hours, at(9) + timedelta(days=1))


def test_a_run_that_could_not_post_is_repeated(world):
    world.site, world.fail_after = [listing("1")], 0
    with pytest.raises(telegram.TelegramError):
        world.run()
    assert monitor.is_due(world.store, [9], NOW)


def test_a_site_with_nothing_anywhere_is_reported(world):
    assert not world.run()
    assert "OLX" in world.posts[0]


def test_broken_site_warns_once_and_again_after_recovery(world):
    world.site = SourceError("HTTP 403")
    assert not world.run()
    assert not world.run()
    assert len(world.posts) == 1 and "HTTP 403" in world.posts[0]
    world.site = [listing("1")]
    assert world.run()
    world.site = SourceError("HTTP 403")
    world.run()
    assert len(world.posts) == 3


@pytest.mark.parametrize("fields, reason", [
    ({}, None),
    ({"area": 49}, "area"),
    ({"area": 201}, "area"),
    ({"floor": 2}, "floor"),
    ({"floor": -1}, None),
    ({"floor": None, "description": "Поверх: 3-й"}, "floor"),
    ({"floor": 1, "description": "на 23-му поверсі"}, "floor"),
    ({"floor": 1, "description": "1 поверх 5-поверхового будинку"}, None),
    ({"floor": None, "area": None}, None),
    ({"title": "Оренда, 15 кВт"}, "power"),
    ({"title": "Оренда, 21 кВт"}, None),
])
def test_filters(fields, reason):
    assert filters.rejection(listing(**fields), SETTINGS["filters"]) == reason


def test_message():
    full = listing(street="вул. Грутліка", house="44", price=1500, currency="USD", title="Оренда 25 кВт")
    assert message.render(full, "м.Київ") == (
        "🏢 м.Київ, вул. Грутліка, 44, 75 м.кв, 1-й поверх, вартість оренди - 1 500 дол., 25 кВт\nOLX · https://olx/1")
    bare = listing(area=None, floor=None, price=None, title="380 В")
    assert message.render(bare, "м.Київ").startswith(
        "🏢 м.Київ, вулиця не вказана, площа не вказана, поверх не вказано, вартість оренди не вказана, потужність не вказана (є 380 В)")
    assert "350 грн (ймовірно, за м²)" in message.render(listing(price=350, area=190), "м.Київ")


def test_many_listings_are_combined():
    assert telegram.batches(["a"] * 15, 15) == [[i] for i in range(15)]
    groups = telegram.batches(["x" * 300] * 40, 15)
    assert sorted(i for g in groups for i in g) == list(range(40))
    assert all(sum(302 for _ in g) <= 4096 for g in groups)
    assert telegram.batches([], 15) == []


def test_olx_ad():
    parsed = olx.parse_page(page([ad()])).ads[0]
    assert (parsed.title, parsed.area, parsed.floor, parsed.price, parsed.district) == ("Оренда, Видубичі", 130, 1, 60000, "Печерський")
    assert (parsed.street, parsed.house) == ("вул. Тестова", "5")
    assert olx.parse_page(page([ad(params=())])).ads[0].floor is None


def test_olx_reads_every_page():
    pages = [page([ad(1), ad(2, city="Буча")], 2), page([ad(3)], 2)]
    urls = []

    def get(url):
        urls.append(url)
        return pages[len(urls) - 1]

    found = olx.fetch({"name": "Київ", "olx": "kiev"}, SETTINGS["filters"], Window(NOW, NEVER, NEVER), get)
    assert [item.id for item in found] == ["1", "3"]
    assert len(urls) == 2 and "page=2" in urls[1]


def test_olx_splits_a_search_that_is_too_long_to_show():
    def get(url):
        low, high = map(int, re.findall(r"%5D=(\d+)", url))
        return page([ad(low), ad(high)], results=1500 if high - low > 100 else 3)

    window = Window(None, NEVER, NEVER)
    found = olx.fetch({"name": "Київ", "olx": "kiev"}, SETTINGS["filters"], window, get)
    assert {item.id for item in found} == {"50", "125", "200"}


@pytest.mark.parametrize("html", ["<html>captcha</html>", "__PRERENDERED_STATE__= \"{}\"", page([{"id": 1}])])
def test_olx_layout_change_is_reported(html):
    with pytest.raises(SourceError):
        olx.parse_page(html)


def test_domria_samples_go_through_the_same_filters():
    kept = [item.id for item in domria.sample() if not filters.rejection(item, SETTINGS["filters"])]
    assert kept == ["sample-1", "sample-2"]


def test_saved_ads_can_be_judged_again(world):
    kept, chair = listing("1", title="Оренда магазину"), listing("2", title="Оренда робочого місця")
    world.site = [kept, chair]
    world.run()
    world.store.record_posted([chair], 50, NOW)  # as if an older filter had let it through
    world.store.db.execute("UPDATE ads SET rejection = NULL")
    posts, lines = len(world.posts), []
    filter_check.report(world.store, SETTINGS["filters"], log=lines.append)
    text = "\n".join(lines)
    assert "CHANGED since the last check of the sites: 1" in text
    assert "ALREADY IN THE GROUP, but left out by the filter now: 1" in text
    assert "kept -> workplace" in text
    assert len(world.posts) == posts
    lines.clear()
    filter_check.report(world.store, SETTINGS["filters"], search="МАГАЗИН", log=lines.append)
    assert lines[0] == '1 saved ads that mention "МАГАЗИН"'


def test_saved_ads_have_no_contacts_and_expire(world):
    world.site = [listing(description="Ціна 45 000 грн, 2026 рік. Тел. +38 (050) 411-42-62, 0671234567, 050_411_42_62, a.b@mail.com, t.me/abc")]
    world.run()
    [(saved, _)] = world.store.saved_ads()
    assert not re.search(r"411|1234|mail|t\.me", saved.description)
    assert "45 000 грн, 2026 рік" in saved.description
    world.site = []
    world.run(NOW + timedelta(days=31))
    assert world.store.saved_ads() == []


@pytest.mark.parametrize("title, expected", [
    ("оренда фасадного приміщення в ТРЦ Термінал - 600 м.кв", "area"),
    ("Оренда МАФ 12 м.кв. на перехресті", "area"),
    ("Оренда приміщень під бізнес від 50 до 400 м.кв", None),
    ("Нерухомість 200-400м2", None),
    ("Оренда приміщення (130 або 260 кв.м.)", None),
    ("Два приміщення 45,9 кв. м + 43 кв м", None),
    ("Приміщення від 45м.кв", None),
    ("Магазин 700 грн/м2", None),
    ("Магазин 700 грн за 1 м2", None),
    ("Магазин 80 м²", None),
    ("Магазин, вул. Микільсько-Ботанічна 14 160 м²", None),
])
def test_size_in_the_title(title, expected):
    assert filters.rejection(listing(title=title, area=100), SETTINGS["filters"]) == expected


def test_misread_bon_prices_are_forgotten_once(tmp_path):
    path = str(tmp_path / "s.sqlite3")
    old = Store(path)
    old.record_posted([listing(source="BON", price=6795), listing("2", price=500)], 50, NOW)
    old.db.execute("PRAGMA user_version = 0")
    store = Store(path)
    fixed = listing(source="BON", price=679.5)
    assert store.old_price(fixed) is None and store.is_posted(fixed)
    store.fill_in_prices([fixed])
    assert Store(path).old_price(listing(source="BON", price=900)) == (679.5, "UAH")
    assert store.old_price(listing("2", price=900)) == (500, "UAH")


def test_known_ads_read_without_text_keep_the_saved_text(world):
    world.site = [listing(description="Текст")]
    world.run()
    assert world.windows[-1].is_known(world.site[0])
    world.site = [listing(area=None)]
    world.run(NOW + timedelta(hours=3))
    [(saved, _)] = world.store.saved_ads()
    assert (saved.description, saved.area) == ("Текст", 75)
