"""Runs the current filter over the saved ads and prints what it does. Posts nothing, saves nothing."""

from collections import Counter

from . import feedback, filters
from .models import Listing
from .store import Store


def _line(listing: Listing) -> str:
    name = listing.title or " ".join(listing.description.split()) or "(no text)"
    area = f"{listing.area:g} m²" if listing.area else "area not stated"
    price = f"{listing.price:g} {listing.currency}" if listing.price else "price not stated"
    return f"  {name[:90]} | {area} | {price} | {listing.url}"


def report_marks(store: Store, rules: dict, search: str = "", log=print) -> None:
    """The ads people marked in the group, to correct the filter by."""
    marks, saved = store.marks(), {(listing.source, listing.id): listing for listing, _ in store.saved_ads()}
    groups = {feedback.REMOVE: [], feedback.DROPPED: [], feedback.VIEWED: []}
    for ad, given in marks.items():
        listing = saved.get(ad)
        if search.lower() in (listing.text if listing else "").lower():
            strongest = next(mark for mark in groups if mark in [mark for mark, _ in given])
            groups[strongest].append((ad, listing, [reason for _, reason in given if reason]))

    removals = groups[feedback.REMOVE]
    kept = sum(1 for _, listing, _ in removals if listing and not filters.rejection(listing, rules))
    log(f"Marked in the group: {len(removals)} to remove ({kept} of them still KEPT by the filter), "
        f"{len(groups[feedback.DROPPED])} dropped, {len(groups[feedback.VIEWED])} viewed")
    for mark, ads in groups.items():
        log(f"::group::MARKED {mark}: {len(ads)}")
        for (source, id), listing, reasons in ads:
            if not listing:
                log(f"  {source} {id}: its text wasn't saved")
                continue
            log(f"  {filters.rejection(listing, rules) or 'KEPT'}\n  {_line(listing)}")
            for reason in reasons:
                log(f"    why: {' '.join(reason.split())}")
            if mark == feedback.REMOVE:
                log(f"    kind: {listing.kind or 'not stated'}, floor: {listing.floor}, text: {' '.join(listing.text.split())}")
        log("::endgroup::")


def report(store: Store, rules: dict, search: str = "", log=print) -> None:
    """With search, only ads whose text contains it."""
    ads = [(listing, before, filters.rejection(listing, rules)) for listing, before in store.saved_ads()
           if search.lower() in listing.text.lower()]
    log(f"{len(ads)} saved ads" + (f' that mention "{search}"' if search else ""))
    for reason, count in Counter(now or "KEPT" for _, _, now in ads).most_common():
        log(f"  {count:5} {reason}")

    def section(title: str, lines: list[str]) -> None:
        log(f"::group::{title}: {len(lines)}")
        for line in lines:
            log(line)
        log("::endgroup::")

    report_marks(store, rules, search, log)
    changed = [(listing, before, now) for listing, before, now in ads if before != now]
    section("CHANGED since the last check of the sites",
            [f"  {before or 'kept'} -> {now or 'kept'}\n  {_line(listing)}" for listing, before, now in changed])
    section("ALREADY IN THE GROUP, but left out by the filter now",
            [f"  {now}\n  {_line(listing)}" for listing, _, now in ads if now and store.is_posted(listing)])
    section("KEPT", [_line(listing) for listing, _, now in ads if not now])
    for reason in sorted({now for _, _, now in ads if now}):
        section(f"LEFT OUT, {reason}", [_line(listing) for listing, _, now in ads if now == reason])
    if not search:
        known = sum(store.is_posted(listing) for listing, _, _ in ads)
        log(f"{store.count_posted() - known} ads in the group can't be checked: their text wasn't saved, or they are off the sites.")
