"""SQLite memory of every listing already seen."""

import sqlite3
from datetime import datetime

from .models import Listing


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS seen (
                source TEXT, id TEXT, property_key TEXT, status TEXT, at TEXT,
                PRIMARY KEY (source, id));
            CREATE INDEX IF NOT EXISTS seen_property ON seen (property_key);
            CREATE TABLE IF NOT EXISTS checks (name TEXT PRIMARY KEY, last_ok TEXT, broken INTEGER DEFAULT 0);
        """)

    def is_seen(self, listing: Listing) -> bool:
        return self.db.execute(
            "SELECT 1 FROM seen WHERE source = ? AND id = ?", (listing.source, listing.id)).fetchone() is not None

    def is_same_property_sent(self, listing: Listing) -> bool:
        key = listing.property_key
        return key is not None and self.db.execute(
            "SELECT 1 FROM seen WHERE property_key = ? AND status IN ('sent', 'baseline')", (key,)).fetchone() is not None

    def record(self, listing: Listing, status: str, now: datetime) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO seen VALUES (?, ?, ?, ?, ?)",
                            (listing.source, listing.id, listing.property_key, status, now.isoformat()))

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
