"""SQLite memory of every listing already posted, of the ads read lately, to try the filter on, and of people's marks."""

import re
import sqlite3
from datetime import datetime, timedelta

from .models import Listing

_NOTICEABLE = 0.02  # prices that sites convert from dollars drift by less than this from day to day

_KEEP_ADS = timedelta(days=30)  # since an ad was last seen on its site
_AD_FIELDS = ("source", "id", "url", "city", "title", "description", "kind", "area", "floor", "price", "currency")
# The memory is public, so contact details stay out of it.
_CONTACT = re.compile(r"(?:\+?\s*3?8)?[\s()_.-]*0(?:[\s()_.-]*\d){9}(?!\d)|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?:https?://)?t\.me/\S+|(?<!\w)@\w{4,}")
_BON_PRICES_FIXED = 1  # value of user_version


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS posted (
                source TEXT, id TEXT, property_key TEXT, at TEXT, price REAL, currency TEXT,
                PRIMARY KEY (source, id));
            CREATE INDEX IF NOT EXISTS posted_property ON posted (property_key);
            CREATE TABLE IF NOT EXISTS checks (name TEXT PRIMARY KEY, last_ok TEXT, broken INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS ads (
                source TEXT, id TEXT, url TEXT, city TEXT, title TEXT, description TEXT, kind TEXT,
                area REAL, floor INTEGER, price REAL, currency TEXT, seen TEXT, rejection TEXT,
                PRIMARY KEY (source, id));
            CREATE TABLE IF NOT EXISTS messages (message_id INTEGER, source TEXT, id TEXT, PRIMARY KEY (message_id, source, id));
            CREATE TABLE IF NOT EXISTS marks (
                source TEXT, id TEXT, message_id INTEGER, who TEXT, how TEXT, mark TEXT, reason TEXT, at TEXT,
                PRIMARY KEY (source, id, message_id, who, how));
            CREATE TABLE IF NOT EXISTS updates (one INTEGER PRIMARY KEY CHECK (one = 1), next INTEGER);
        """)
        # The price is 0 when the ad states none, and NULL for ads posted before prices were remembered.
        if "price" not in [column[1] for column in self.db.execute("PRAGMA table_info(posted)")]:
            self.db.executescript("ALTER TABLE posted ADD COLUMN price REAL; ALTER TABLE posted ADD COLUMN currency TEXT;")

        # BON's prices with a fraction were read ten times too high. Take the right ones from the next check,
        # so that nothing is posted as a new price only because of that.
        if self.db.execute("PRAGMA user_version").fetchone()[0] < _BON_PRICES_FIXED:
            self.db.executescript(f"UPDATE posted SET price = NULL WHERE source = 'BON'; PRAGMA user_version = {_BON_PRICES_FIXED};")

    def is_posted(self, listing: Listing) -> bool:
        return self._posted_price(listing) is not None

    def _posted_price(self, listing: Listing) -> tuple[float | None, str | None] | None:
        return self.db.execute("SELECT price, currency FROM posted WHERE source = ? AND id = ?",
                               (listing.source, listing.id)).fetchone()

    def old_price(self, listing: Listing) -> tuple[float, str] | None:
        """The price the listing was last posted with, if it is noticeably different now."""
        price, currency = self._posted_price(listing) or (None, None)
        if price is None or not listing.price:
            return None
        if currency == listing.currency and abs(listing.price - price) <= price * _NOTICEABLE:
            return None
        return price, currency

    def fill_in_prices(self, listings: list[Listing]) -> None:
        """Gives ads posted before prices were remembered a price to compare with."""
        with self.db:
            self.db.executemany("UPDATE posted SET price = ?, currency = ? WHERE source = ? AND id = ? AND price IS NULL",
                                [(item.price or 0, item.currency, item.source, item.id) for item in listings])

    def is_property_posted(self, key: str | None) -> bool:
        return key is not None and self.db.execute(
            "SELECT 1 FROM posted WHERE property_key = ?", (key,)).fetchone() is not None

    def record_posted(self, listings: list[Listing], message_id: int, now: datetime) -> None:
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO posted VALUES (?, ?, ?, ?, ?, ?)",
                                [(item.source, item.id, item.property_key, now.isoformat(), item.price or 0, item.currency)
                                 for item in listings])
            self.db.executemany("INSERT OR REPLACE INTO messages VALUES (?, ?, ?)",
                                [(message_id, item.source, item.id) for item in listings])

    def ads_in_message(self, message_id: int) -> list[tuple[str, str]]:
        return self.db.execute("SELECT source, id FROM messages WHERE message_id = ?", (message_id,)).fetchall()

    def find_ad(self, source: str, url: str) -> tuple[str, str] | None:
        return self.db.execute("SELECT source, id FROM ads WHERE source = ? AND url = ?", (source, url)).fetchone()

    def next_update(self) -> int | None:
        """The number of the first Telegram update that isn't handled yet."""
        row = self.db.execute("SELECT next FROM updates").fetchone()
        return row and row[0]

    def set_next_update(self, number: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO updates VALUES (1, ?)", (number,))

    def set_mark(self, ad: tuple[str, str], message_id: int, who: str, how: str, mark: str | None, reason: str, at: str) -> None:
        """Replaces what this person said about the ad in this message in the same way. No mark takes it back."""
        self.db.execute("DELETE FROM marks WHERE source = ? AND id = ? AND message_id = ? AND who = ? AND how = ?",
                        (*ad, message_id, who, how))
        if mark:
            self.db.execute("INSERT INTO marks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (*ad, message_id, who, how, mark, _CONTACT.sub(" [contact] ", reason).strip(), at))

    def marks(self) -> dict[tuple[str, str], list[tuple[str, str]]]:
        """Each marked ad's marks and reasons, the oldest first."""
        found = {}
        for source, id, mark, reason in self.db.execute("SELECT source, id, mark, reason FROM marks ORDER BY at"):
            found.setdefault((source, id), []).append((mark, reason))
        return found

    def save_ads(self, judged: list[tuple[Listing, str | None]], now: datetime) -> None:
        """Remembers ads as they were read, with the filter's verdict: a reason to leave it out, or None."""
        rows = []
        for item, reason in judged:
            if not item.description and self.has_text(item):  # BON doesn't open the pages of known ads again
                with self.db:
                    self.db.execute("UPDATE ads SET seen = ? WHERE source = ? AND id = ?", (now.isoformat(), item.source, item.id))
                continue
            values = {field: getattr(item, field) for field in _AD_FIELDS}
            for field in ("title", "description"):
                values[field] = _CONTACT.sub(" [contact] ", values[field])
            rows.append((*values.values(), now.isoformat(), reason))
        with self.db:
            self.db.executemany(f"INSERT OR REPLACE INTO ads VALUES ({', '.join('?' * (len(_AD_FIELDS) + 2))})", rows)

    def has_text(self, listing: Listing) -> bool:
        return self.db.execute("SELECT 1 FROM ads WHERE source = ? AND id = ? AND description != ''",
                               (listing.source, listing.id)).fetchone() is not None

    def forget_old_ads(self, now: datetime) -> None:
        with self.db:
            self.db.execute("DELETE FROM ads WHERE julianday(seen) < julianday(?)"
                            " AND NOT EXISTS (SELECT 1 FROM marks WHERE marks.source = ads.source AND marks.id = ads.id)", ((now - _KEEP_ADS).isoformat(),))

    def saved_ads(self) -> list[tuple[Listing, str | None]]:
        """Every remembered ad, with the verdict it got when it was read."""
        rows = self.db.execute(f"SELECT {', '.join(_AD_FIELDS)}, rejection FROM ads ORDER BY source, city, id")
        return [(Listing(**dict(zip(_AD_FIELDS, row))), row[-1]) for row in rows]

    def count_posted(self) -> int:
        return self.db.execute("SELECT count(*) FROM posted").fetchone()[0]

    def last_ok(self, name: str) -> datetime | None:
        row = self.db.execute("SELECT last_ok FROM checks WHERE name = ?", (name,)).fetchone()
        return datetime.fromisoformat(row[0]) if row and row[0] else None

    def mark_ok(self, name: str, now: datetime) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO checks VALUES (?, ?, 0)", (name, now.isoformat()))

    def is_broken(self, name: str) -> bool:
        row = self.db.execute("SELECT broken FROM checks WHERE name = ?", (name,)).fetchone()
        return bool(row and row[0])

    def mark_broken(self, name: str) -> None:
        with self.db:
            self.db.execute("INSERT INTO checks VALUES (?, NULL, 1) ON CONFLICT (name) DO UPDATE SET broken = 1", (name,))
