"""SQLite memory of every listing already posted, and the price it was posted with."""

import sqlite3
from datetime import datetime

from .models import Listing

_NOTICEABLE = 0.02  # prices that sites convert from dollars drift by less than this from day to day


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS posted (
                source TEXT, id TEXT, property_key TEXT, at TEXT, price REAL, currency TEXT,
                PRIMARY KEY (source, id));
            CREATE INDEX IF NOT EXISTS posted_property ON posted (property_key);
            CREATE TABLE IF NOT EXISTS checks (name TEXT PRIMARY KEY, last_ok TEXT, broken INTEGER DEFAULT 0);
        """)
        # The price is 0 when the ad states none, and NULL for ads posted before prices were remembered.
        if "price" not in [column[1] for column in self.db.execute("PRAGMA table_info(posted)")]:
            self.db.executescript("ALTER TABLE posted ADD COLUMN price REAL; ALTER TABLE posted ADD COLUMN currency TEXT;")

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

    def record_posted(self, listings: list[Listing], now: datetime) -> None:
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO posted VALUES (?, ?, ?, ?, ?, ?)",
                                [(item.source, item.id, item.property_key, now.isoformat(), item.price or 0, item.currency)
                                 for item in listings])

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
