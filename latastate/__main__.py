import argparse
import os
import sys
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import feedback, filter_check, filters, message, monitor
from .sources import Check, SourceError, Window, bon, domik, domria, lun, olx
from .store import Store
from .telegram import Telegram

_SETTINGS = Path(__file__).parent.parent / "settings.toml"
_PREVIEW_LINES = 10


def all_checks(settings: dict) -> list[Check]:
    return [check for site in (olx, lun, bon, domik) for check in site.checks(settings)]


def preview(settings: dict, now: datetime) -> bool:
    """Reads the live sites and prints some of what matches, posting and remembering nothing."""
    labels = {city["name"]: city["label"] for city in settings["cities"]}
    window = Window(since=now - timedelta(days=1), is_posted=lambda listing: False, is_known=lambda listing: False)
    ok = True
    for check in all_checks(settings):
        try:
            ads = list(check.read(window))
        except SourceError as error:
            print(f"== {check.name}: FAILED, {error}")
            ok = False
            continue
        matching = [a for a in ads if not filters.rejection(a, settings["filters"])]
        print(f"== {check.name}: {len(ads)} read, {len(matching)} match")
        for listing in matching[:_PREVIEW_LINES]:
            print(message.render(listing, labels[listing.city]))
    print("== DOM.RIA (invented samples, never posted)")
    for listing in domria.sample():
        if not filters.rejection(listing, settings["filters"]):
            print(message.render(listing, labels[listing.city]))
    return ok


def read_ads(settings: dict, store: Store, now: datetime) -> bool:
    """Reads the live sites into the saved ads, posting nothing."""
    window = Window(since=None, is_posted=lambda listing: False, is_known=lambda listing: False)
    before = {(listing.source, listing.id): reason for listing, reason in store.saved_ads()}
    ok = True
    for check in all_checks(settings):
        try:
            found = list(check.read(window))
        except SourceError as error:
            print(f"{check.name}: FAILED, {error}")
            ok = False
            continue
        print(f"{check.name}: {len(found)} read")
        # Keep the verdict of the last real check, so that the report can compare with it.
        store.save_ads([(a, before.get((a.source, a.id), filters.rejection(a, settings["filters"]))) for a in found], now)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(prog="latastate", description="Posts new commercial rentals to Telegram.")
    parser.add_argument("--preview", action="store_true", help="print current matches; post and save nothing")
    parser.add_argument("--check-telegram", action="store_true", help="test the token and group; post nothing")
    parser.add_argument("--check-filter", action="store_true", help="run the filter over the saved ads and print the result; post nothing")
    parser.add_argument("--marks", action="store_true", help="print the ads that people marked in the group; post nothing")
    parser.add_argument("--read-sites", action="store_true", help="with --check-filter: read the sites first; happens anyway if no ads are saved")
    parser.add_argument("--search", default="", help="with --check-filter or --marks: only ads that mention this")
    parser.add_argument("--ignore-quiet-hours", action="store_true")
    parser.add_argument("--if-due", action="store_true", help="do nothing if the last of the check hours is already covered")
    parser.add_argument("--db", default="latastate.sqlite3")
    args = parser.parse_args()
    settings = tomllib.loads(_SETTINGS.read_text(encoding="utf-8"))
    now = datetime.now(ZoneInfo(settings["timezone"]))

    if args.preview:
        return 0 if preview(settings, now) else 1

    if args.marks:
        filter_check.report_marks(Store(args.db), settings["filters"], args.search.strip())
        return 0

    if args.check_filter:
        store = Store(args.db)
        ok = read_ads(settings, store, now) if args.read_sites or not store.saved_ads() else True
        filter_check.report(store, settings["filters"], args.search.strip())
        return 0 if ok else 1

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set. Add it in GitHub: Settings > Secrets and variables > Actions.")
        return 1
    bot = Telegram(token, settings["telegram"]["chat_id"])
    if args.check_telegram:
        print(bot.check())
        return 0

    store = Store(args.db)
    feedback.collect(bot, store)  # on every run, because Telegram keeps the marks for 24 hours only

    start, end = settings["quiet_hours"]
    if start <= now.hour < end and not args.ignore_quiet_hours:
        print(f"Quiet hours ({now:%H:%M}), nothing to do.")
        return 0
    if args.if_due and not monitor.is_due(store, settings["check_hours"], now):
        print("Already checked since the last check hour, nothing to do.")
        return 0
    return 0 if monitor.run(settings, all_checks(settings), store, now, bot.send) else 1


if __name__ == "__main__":
    sys.exit(main())
