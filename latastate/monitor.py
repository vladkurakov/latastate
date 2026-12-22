"""One run: read each site and city, keep what is new and matches, post it, remember it."""

from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from . import filters, message, telegram
from .models import Listing
from .sources import Check, SourceError, Window
from .store import Store

_OVERLAP = timedelta(hours=6)  # re-read a little, in case an ad appears late in the search


def pick_new(found: list[Listing], pending: list[Listing], store: Store, settings: dict, now: datetime, baseline: bool) -> tuple[list[Listing], Counter]:
    """Unseen listings worth posting, given those already waiting to be posted. Everything else is recorded so it isn't looked at again."""
    oldest = now - timedelta(days=settings["filters"]["max_age_days"])
    fresh, outcome = [], Counter()
    batch_ids = {(item.source, item.id) for item in pending}
    batch_keys = {item.property_key for item in pending} - {None}
    for listing in found:
        if store.is_seen(listing.source, listing.id) or (listing.source, listing.id) in batch_ids:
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


def run(settings: dict, checks: list[Check], store: Store, now: datetime, send: Callable[[str], None], log: Callable = print) -> bool:
    """Returns False if any site could not be read."""
    labels = {city["name"]: city["label"] for city in settings["cities"]}
    oldest = now - timedelta(days=settings["filters"]["max_age_days"])
    fresh, problems, checked, read = [], {}, [], Counter()
    for check in checks:
        last_ok = store.last_ok(check.name)
        if last_ok and now - last_ok < check.every:
            continue
        since = max(last_ok - _OVERLAP, oldest) if last_ok else oldest
        try:
            found = list(check.read(Window(since, oldest, store.is_seen)))
        except SourceError as error:
            log(f"{check.name}: FAILED, {error}")
            problems[check.name] = str(error)
            continue
        # A site's first check only memorises what is already listed.
        new, outcome = pick_new(found, fresh, store, settings, now, baseline=last_ok is None)
        log(f"{check.name}: {len(found)} read, {dict(outcome)}")
        fresh += new
        read[check.source] += len(found)
        checked.append(check)
    for source in {check.source for check in checked}:
        if not read[source]:  # one small town may have nothing, but not all of them
            problems[source] = "жодного оголошення в жодному місті"

    texts = [message.render(listing, labels[listing.city]) for listing in fresh]
    for group in telegram.batches(texts, settings["telegram"]["single_message_limit"]):
        if group:
            send("\n\n".join(texts[i] for i in group))
            for i in group:
                store.record(fresh[i], "sent", now)
    # Only now: if posting failed above, the next run has to read the same period again.
    for check in checked:
        store.mark_ok(check.name, now)

    newly_broken = {check: problem for check, problem in problems.items() if not store.is_broken(check)}
    if newly_broken:
        send("⚠️ Не вдалося перевірити: " + "; ".join(f"{c} ({p})" for c, p in newly_broken.items()))
        for check in newly_broken:
            store.mark_broken(check)
    return not problems
