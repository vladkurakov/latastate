import json
import re
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from latastate import filters, message, monitor, telegram
from latastate.models import Listing
from latastate.sources import Check, SourceError, Window, domria, olx
from latastate.store import Store

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
SETTINGS = tomllib.loads((Path(__file__).parent.parent / "settings.toml").read_text(encoding="utf-8"))


def listing(id="1", **fields):
    return Listing(**{"source": "OLX", "id": id, "url": f"https://olx/{id}", "city": "Київ", "title": "Оренда",
                      "area": 75, "floor": 1, "price": 60000, "created": NOW, "refreshed": NOW, **fields})


def ad(id=1, city="Київ", params=(("floor", "1"), ("total_area", "130")), refreshed="2026-12-22T11:07:12+02:00", promoted=False):
    return {"id": id, "title": "Оренда,  Видубичі", "description": "Світло 30 кВт<br />вул. Тестова, 5", "url": f"https://olx/{id}",
            "createdTime": "2026-12-22T11:00:00+02:00", "lastRefreshTime": refreshed, "isPromoted": promoted,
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
        every = timedelta(0)
        fail_after = None

        def send(self, text):
            if len(self.posts) == self.fail_after:
                raise telegram.TelegramError("sendMessage: timed out")
            self.posts.append(text)

        def run(self, now=NOW):
            def read(window):
                self.windows.append(window)
                if isinstance(self.site, Exception):
                    raise self.site
                return self.site
            checks = [Check("OLX", "Київ", read, self.every), *self.more]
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


def test_a_daily_site_is_skipped_until_the_next_day(world):
    world.site, world.every = [listing("1")], timedelta(hours=20)
    world.run()
    world.run(NOW + timedelta(hours=3))
    assert len(world.windows) == 1
    world.run(NOW + timedelta(hours=24))
    assert len(world.windows) == 2 and world.windows[1].since == NOW - timedelta(hours=6)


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
    parsed, promoted = olx.parse_page(page([ad(promoted=True)])).ads[0]
    assert promoted
    assert (parsed.title, parsed.area, parsed.floor, parsed.price, parsed.district) == ("Оренда, Видубичі", 130, 1, 60000, "Печерський")
    assert (parsed.street, parsed.house) == ("вул. Тестова", "5")
    assert olx.parse_page(page([ad(params=())])).ads[0][0].floor is None


def test_olx_reads_pages_until_they_are_older_than_the_last_check():
    old = "2026-12-01T10:00:00+02:00"
    pages = [page([ad(1), ad(2, city="Буча")], 3), page([ad(3, refreshed=old), ad(4, promoted=True)], 3), page([ad(5)], 3)]
    urls = []

    def get(url):
        urls.append(url)
        return pages[len(urls) - 1]

    window = Window(NOW - timedelta(days=1), lambda source, id: False)
    found = olx.fetch({"name": "Київ", "olx": "kiev"}, SETTINGS["filters"], window, get)
    assert [item.id for item in found] == ["1", "3", "4"]
    assert len(urls) == 2 and "page=2" in urls[1]


def test_olx_splits_a_first_search_that_is_too_long_to_show():
    def get(url):
        low, high = map(int, re.findall(r"%5D=(\d+)", url))
        return page([ad(low), ad(high)], results=1500 if high - low > 100 else 3)

    window = Window(None, lambda source, id: False)
    found = olx.fetch({"name": "Київ", "olx": "kiev"}, SETTINGS["filters"], window, get)
    assert {item.id for item in found} == {"50", "125", "200"}


@pytest.mark.parametrize("html", ["<html>captcha</html>", "__PRERENDERED_STATE__= \"{}\"", page([{"id": 1}])])
def test_olx_layout_change_is_reported(html):
    with pytest.raises(SourceError):
        olx.parse_page(html)


def test_domria_samples_go_through_the_same_filters():
    kept = [item.id for item in domria.sample() if not filters.rejection(item, SETTINGS["filters"])]
    assert kept == ["sample-1", "sample-2"]
