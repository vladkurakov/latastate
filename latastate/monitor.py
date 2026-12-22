"""One run: read each city, keep what is new and matches, post it, remember it."""

from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from . import filters, message, telegram
from .models import Listing
from .sources import SourceError
from .store import Store

_OVERLAP = timedelta(hours=6)  # re-read a little, in case an ad appears late in the search


def pick_new(found: list[Listing], store: Store, settings: dict, now: datetime, baseline: bool) -> tuple[list[Listing], Counter]:
    """Unseen listings worth posting. Everything else is recorded so it isn't looked at again."""
    oldest = now - timedelta(days=settings["filters"]["max_age_days"])
    fresh, outcome, batch_ids, batch_keys = [], Counter(), set(), set()
    for listing in found:
        if store.is_seen(listing) or (listing.source, listing.id) in batch_ids:
            outcome["already seen"] += 1
            continue
        batch_ids.add((listing.source, listing.id))
        reason = filters.rejection(listing, settings["filters"])
        if reason:
            status = f"rejected: {reason}"
        elif baseline:
            status = "baseline"
        elif listing.created and listing.created < oldest:
            status = "old"
        elif store.is_same_property_sent(listing) or listing.property_key in batch_keys:
            status = "same property"
        else:
            outcome["new"] += 1
            fresh.append(listing)
            batch_keys.update(filter(None, [listing.property_key]))
            continue  # recorded once it has been posted
        outcome[status] += 1
        store.record(listing, status, now)
    return fresh, outcome


def run(settings: dict, store: Store, now: datetime, fetch: Callable, send: Callable[[str], None], log: Callable = print) -> bool:
    """Returns False if any city could not be read."""
    labels = {city["name"]: city["label"] for city in settings["cities"]}
    max_age = timedelta(days=settings["filters"]["max_age_days"])
    fresh, problems, checked, read = [], {}, [], 0
    for city in settings["cities"]:
        check = f"OLX {city['name']}"
        last_ok = store.last_ok(check)
        since = max(last_ok - _OVERLAP, now - max_age) if last_ok else now - max_age
        try:
            found = list(fetch(city, settings["filters"], since))
        except SourceError as error:
            log(f"{check}: FAILED, {error}")
            problems[check] = str(error)
            continue
        new, outcome = pick_new(found, store, settings, now, baseline=last_ok is None)
        log(f"{check}: {len(found)} read, {dict(outcome)}")
        fresh += new
        read += len(found)
        checked.append(check)
    if checked and not read:  # one small town may have nothing, but not all of them
        problems["OLX"] = "жодного оголошення в жодному місті"

    texts = [message.render(listing, labels[listing.city]) for listing in fresh]
    for group in telegram.batches(texts, settings["telegram"]["single_message_limit"]):
        if group:
            send("\n\n".join(texts[i] for i in group))
            for i in group:
                store.record(fresh[i], "sent", now)
    # Only now: if posting failed above, the next run has to read the same period again.
    for check in checked:
        store.mark_ok(check, now)

    newly_broken = {check: problem for check, problem in problems.items() if not store.is_broken(check)}
    if newly_broken:
        send("⚠️ Не вдалося перевірити: " + "; ".join(f"{c} ({p})" for c, p in newly_broken.items()))
        for check in newly_broken:
            store.mark_broken(check)
    return not problems
