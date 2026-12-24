"""One run: read each site and city, post what matches and is new or has a new price, remember it."""

from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from . import filters, message, telegram
from .models import Listing
from .sources import Check, SourceError, Window
from .store import Store

_OVERLAP = timedelta(hours=6)  # re-read a little, in case an ad appears late in the search
_RUN = "Monitor"  # the name under which the store remembers whole runs


def is_due(store: Store, check_hours: list[int], now: datetime) -> bool:
    """True if nothing has run since the last of the day's check hours. False before the first of them."""
    passed = [hour for hour in check_hours if hour <= now.hour]
    if not passed:
        return False
    last = store.last_ok(_RUN)
    return last is None or last < now.replace(hour=max(passed), minute=0, second=0, microsecond=0)


def pick_unposted(found: list[Listing], store: Store, rules: dict) -> tuple[list[Listing], Counter]:
    unposted, outcome, ids, keys = [], Counter(), set(), set()
    for listing in found:
        if listing.id in ids:
            continue
        ids.add(listing.id)
        key = listing.property_key
        reason = filters.rejection(listing, rules)
        if store.is_posted(listing) and (reason or not store.old_price(listing)):
            outcome["already posted"] += 1
        elif store.is_posted(listing):
            outcome["new price"] += 1
            unposted.append(listing)
        elif reason:
            outcome[f"rejected: {reason}"] += 1
        elif key in keys or store.is_property_posted(key):
            outcome["same property"] += 1
        else:
            outcome["new"] += 1
            unposted.append(listing)
            keys.update({key} - {None})
    return unposted, outcome


def run(settings: dict, checks: list[Check], store: Store, now: datetime, send: Callable[[str], int], log: Callable = print) -> bool:
    """Returns False if any site could not be read."""
    labels = {city["name"]: city["label"] for city in settings["cities"]}
    problems, read = {}, Counter()
    for check in checks:
        last_ok = store.last_ok(check.name)
        window = Window(last_ok and last_ok - _OVERLAP, store.is_posted,
                        lambda listing: store.is_posted(listing) and not store.old_price(listing) and store.has_text(listing))
        try:
            found = list(check.read(window))
        except SourceError as error:
            log(f"{check.name}: FAILED, {error}")
            problems[check.name] = str(error)
            continue
        read[check.source] += len(found)
        store.save_ads([(listing, filters.rejection(listing, settings["filters"])) for listing in found], now)
        listings, outcome = pick_unposted(found, store, settings["filters"])
        log(f"{check.name}: {len(found)} read, {dict(outcome)}")
        texts = [message.render(listing, labels[listing.city], store.old_price(listing)) for listing in listings]
        for group in telegram.batches(texts, settings["telegram"]["single_message_limit"]):
            message_id = send("\n\n".join(texts[i] for i in group))
            store.record_posted([listings[i] for i in group], message_id, now)
        store.fill_in_prices(found)
        # Only now: if posting failed above, the next run has to read the same period again.
        store.mark_ok(check.name, now)
    for source, count in read.items():
        if not count:  # one small town may have nothing, but not all of them
            problems[source] = "жодного оголошення в жодному місті"

    newly_broken = {name: problem for name, problem in problems.items() if not store.is_broken(name)}
    if newly_broken:
        send("⚠️ Не вдалося перевірити: " + "; ".join(f"{name} ({problem})" for name, problem in newly_broken.items()))
        for name in newly_broken:
            store.mark_broken(name)
    store.forget_old_ads(now)
    store.mark_ok(_RUN, now)
    return not problems
