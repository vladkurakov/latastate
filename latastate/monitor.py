"""One run: read each site and city, post what matches and wasn't posted before, remember it."""

from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from . import filters, message, telegram
from .models import Listing
from .sources import Check, SourceError, Window
from .store import Store

_OVERLAP = timedelta(hours=6)  # re-read a little, in case an ad appears late in the search


def pick_unposted(found: list[Listing], store: Store, rules: dict) -> tuple[list[Listing], Counter]:
    unposted, outcome, ids, keys = [], Counter(), set(), set()
    for listing in found:
        if listing.id in ids:
            continue
        ids.add(listing.id)
        key = listing.property_key
        reason = filters.rejection(listing, rules)
        if store.is_posted(listing.source, listing.id):
            outcome["already posted"] += 1
        elif reason:
            outcome[f"rejected: {reason}"] += 1
        elif key in keys or store.is_property_posted(key):
            outcome["same property"] += 1
        else:
            outcome["new"] += 1
            unposted.append(listing)
            keys.update({key} - {None})
    return unposted, outcome


def run(settings: dict, checks: list[Check], store: Store, now: datetime, send: Callable[[str], None], log: Callable = print) -> bool:
    """Returns False if any site could not be read."""
    labels = {city["name"]: city["label"] for city in settings["cities"]}
    problems, read = {}, Counter()
    for check in checks:
        last_ok = store.last_ok(check.name)
        if last_ok and now - last_ok < check.every:
            continue
        try:
            found = list(check.read(Window(last_ok and last_ok - _OVERLAP, store.is_posted)))
        except SourceError as error:
            log(f"{check.name}: FAILED, {error}")
            problems[check.name] = str(error)
            continue
        read[check.source] += len(found)
        listings, outcome = pick_unposted(found, store, settings["filters"])
        log(f"{check.name}: {len(found)} read, {dict(outcome)}")
        texts = [message.render(listing, labels[listing.city]) for listing in listings]
        for group in telegram.batches(texts, settings["telegram"]["single_message_limit"]):
            send("\n\n".join(texts[i] for i in group))
            store.record_posted([listings[i] for i in group], now)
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
    return not problems
