"""SQLite memory of every listing already posted."""

import sqlite3
from datetime import datetime

from .models import Listing


class Store:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS posted (
                source TEXT, id TEXT, property_key TEXT, at TEXT,
                PRIMARY KEY (source, id));
            CREATE INDEX IF NOT EXISTS posted_property ON posted (property_key);
            CREATE TABLE IF NOT EXISTS checks (name TEXT PRIMARY KEY, last_ok TEXT, broken INTEGER DEFAULT 0);
        """)

    def is_posted(self, source: str, id: str) -> bool:
        return self.db.execute("SELECT 1 FROM posted WHERE source = ? AND id = ?", (source, id)).fetchone() is not None

    def is_property_posted(self, key: str | None) -> bool:
        return key is not None and self.db.execute(
            "SELECT 1 FROM posted WHERE property_key = ?", (key,)).fetchone() is not None

    def record_posted(self, listings: list[Listing], now: datetime) -> None:
        with self.db:
            self.db.executemany("INSERT INTO posted VALUES (?, ?, ?, ?)",
                                [(item.source, item.id, item.property_key, now.isoformat()) for item in listings])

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
