from . import extract, purpose
from .models import Listing


def rejection(listing: Listing, rules: dict) -> str | None:
    """Why the listing doesn't match, or None if it does. Unknown fields never reject."""
    if listing.area is not None and not rules["area_min"] <= listing.area <= rules["area_max"]:
        return "area"
    # Sellers put a size in the site's field that gets them into more searches, and the real one in the title.
    sizes = extract.title_areas(listing.title)
    if sizes and not any(rules["area_min"] <= size <= rules["area_max"] for size in (*sizes, sum(sizes))):
        return "area"
    # Sellers often leave a site's floor field at 1, so the text has to agree.
    if any(floor is not None and floor > rules["floor_max"] for floor in (listing.floor, extract.floor(listing.text))):
        return "floor"
    unsuitable = purpose.rejection(listing)
    if unsuitable:
        return unsuitable
    power = extract.power_kw(listing.text)
    if power is None:
        return None if rules["keep_unknown_power"] else "power not stated"
    return "power" if power < rules["power_min_kw"] else None
