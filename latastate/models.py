from dataclasses import dataclass
from datetime import datetime


@dataclass
class Listing:
    source: str
    id: str
    url: str
    city: str
    title: str
    description: str = ""
    area: float | None = None
    floor: int | None = None  # 0 or below means basement
    price: float | None = None
    currency: str = "UAH"
    district: str | None = None
    street: str | None = None
    house: str | None = None
    created: datetime | None = None
    refreshed: datetime | None = None

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.description}"

    @property
    def property_key(self) -> str | None:
        """Identifies the premises across ads and sites, when the address is exact enough."""
        if not (self.street and self.house and self.area):
            return None
        street = self.street.split(" ", 1)[-1]  # without "вул.", which not every ad has
        return "|".join((self.city, street, self.house, str(round(self.area)))).lower()
