from . import extract, purpose
from .models import Listing


def rejection(listing: Listing, rules: dict) -> str | None:
    """Why the listing doesn't match, or None if it does. Unknown fields never reject."""
    if listing.area is not None and not rules["area_min"] <= listing.area <= rules["area_max"]:
        return "area"
    if listing.floor is not None and listing.floor > rules["floor_max"]:
        return "floor"
    if purpose.is_storage(listing):
        return "storage"
    power = extract.power_kw(listing.text)
    if power is None:
        return None if rules["keep_unknown_power"] else "power not stated"
    return "power" if power < rules["power_min_kw"] else None
