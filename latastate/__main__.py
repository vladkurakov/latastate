import argparse
import os
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import filters, message, monitor
from .sources import SourceError, domria, olx
from .store import Store
from .telegram import Telegram

_SETTINGS = Path(__file__).parent.parent / "settings.toml"


def preview(settings: dict) -> bool:
    """Reads the live site and prints what matches, posting and remembering nothing."""
    labels = {city["name"]: city["label"] for city in settings["cities"]}
    ok = True
    for city in settings["cities"]:
        page = olx.search_url(city["olx"], settings["filters"], 1)
        try:
            ads = [listing for listing, _ in olx.parse_page(olx.download(page))[0]]
        except SourceError as error:
            print(f"== OLX {city['name']}: FAILED, {error}")
            ok = False
            continue
        matching = [a for a in ads if a.city == city["name"] and not filters.rejection(a, settings["filters"])]
        print(f"== OLX {city['name']}: {len(ads)} on the first page, {len(matching)} match")
        for listing in matching:
            print(message.render(listing, labels[listing.city]))
    print("== DOM.RIA (invented samples, never posted)")
    for listing in domria.sample():
        if not filters.rejection(listing, settings["filters"]):
            print(message.render(listing, labels[listing.city]))
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(prog="latastate", description="Posts new commercial rentals to Telegram.")
    parser.add_argument("--preview", action="store_true", help="print current matches; post and save nothing")
    parser.add_argument("--check-telegram", action="store_true", help="test the token and group; post nothing")
    parser.add_argument("--ignore-quiet-hours", action="store_true")
    parser.add_argument("--db", default="latastate.sqlite3")
    args = parser.parse_args()
    settings = tomllib.loads(_SETTINGS.read_text(encoding="utf-8"))
    now = datetime.now(ZoneInfo(settings["timezone"]))

    if args.preview:
        return 0 if preview(settings) else 1

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set. Add it in GitHub: Settings > Secrets and variables > Actions.")
        return 1
    bot = Telegram(token, settings["telegram"]["chat_id"])
    if args.check_telegram:
        print(bot.check())
        return 0

    start, end = settings["quiet_hours"]
    if start <= now.hour < end and not args.ignore_quiet_hours:
        print(f"Quiet hours ({now:%H:%M}), nothing to do.")
        return 0
    return 0 if monitor.run(settings, Store(args.db), now, olx.fetch, bot.send) else 1


if __name__ == "__main__":
    sys.exit(main())
