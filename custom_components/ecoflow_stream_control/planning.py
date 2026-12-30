"""Price planning: the N cheapest and N most expensive quarters per day.

Free of Home Assistant imports. Works on the attributes of a price sensor that
exposes its prices as a list of entries with a start time and a price, such as
the Nord Pool custom integration (raw_today / raw_tomorrow), ENTSO-e
(prices_today / prices_tomorrow), Frank Energie (prices), Frank Quarter
Prices (prices, with total_price_eur_kwh per block), Zonneplan (forecast,
with electricity_price per hour) and epexprijzen.nl (today / tomorrow, with
t as start time). The unit does not matter: the quarters are
only ranked against each other.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

KIND_NORMAL = "normal"
KIND_CHEAP = "cheap"
KIND_EXPENSIVE = "expensive"

QUARTER = timedelta(minutes=15)
START_KEYS = ("start", "from", "time", "start_time", "datetime", "t")
END_KEYS = ("end", "till", "to", "end_time")
PRICE_KEYS = ("value", "price", "total_price_eur_kwh", "electricity_price")


@dataclass(frozen=True)
class Slot:
    """One quarter of an hour with its price."""

    start: datetime
    end: datetime
    price: float
    kind: str = KIND_NORMAL

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "price": self.price,
            "kind": self.kind,
        }


def _to_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return parsed if parsed.tzinfo is not None else None


def _first(entry: Mapping[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in entry and entry[key] is not None:
            return entry[key]
    return None


def parse_prices(attributes: Mapping[str, Any]) -> list[tuple[datetime, datetime | None, float]]:
    """Collect (start, end, price) from every list attribute that looks like prices."""
    found: dict[datetime, tuple[datetime, datetime | None, float]] = {}
    for value in attributes.values():
        if not isinstance(value, (list, tuple)):
            continue
        for entry in value:
            if not isinstance(entry, Mapping):
                continue
            start = _to_datetime(_first(entry, START_KEYS))
            price = _first(entry, PRICE_KEYS)
            if start is None or isinstance(price, bool):
                continue
            try:
                price = float(price)
            except (TypeError, ValueError):
                continue
            found[start] = (start, _to_datetime(_first(entry, END_KEYS)), price)
    return sorted(found.values(), key=lambda item: item[0])


def to_quarters(prices: list[tuple[datetime, datetime | None, float]]) -> list[Slot]:
    """Split every price entry into quarters, so hourly prices work too."""
    slots: list[Slot] = []
    for index, (start, end, price) in enumerate(prices):
        if end is None or end <= start:
            following = prices[index + 1][0] if index + 1 < len(prices) else None
            if following is not None and QUARTER <= following - start <= timedelta(hours=1):
                end = following
            elif index > 0:
                end = start + (start - prices[index - 1][0])
            else:
                end = start + timedelta(hours=1)
        count = max(1, min(4, round((end - start) / QUARTER)))
        for part in range(count):
            begin = start + part * QUARTER
            slots.append(Slot(begin, begin + QUARTER, price))
    return slots


def mark_slots(slots: list[Slot], cheap_count: int, expensive_count: int) -> list[Slot]:
    """Mark the cheapest and the most expensive of the given quarters.

    The cheapest are picked first; the most expensive come from what is left, so
    a quarter is never both. Equal prices: the earliest quarter wins.
    """
    cheap_count = max(0, min(int(cheap_count), len(slots)))
    expensive_count = max(0, min(int(expensive_count), len(slots) - cheap_count))
    by_price = sorted(slots, key=lambda slot: (slot.price, slot.start))
    cheap = {slot.start for slot in by_price[:cheap_count]}
    rest = [slot for slot in slots if slot.start not in cheap]
    by_price_desc = sorted(rest, key=lambda slot: (-slot.price, slot.start))
    expensive = {slot.start for slot in by_price_desc[:expensive_count]}
    return [
        Slot(
            slot.start,
            slot.end,
            slot.price,
            KIND_CHEAP if slot.start in cheap else KIND_EXPENSIVE if slot.start in expensive else KIND_NORMAL,
        )
        for slot in slots
    ]


def build_schedule(
    attributes: Mapping[str, Any],
    cheap_count: int,
    expensive_count: int,
    timezone: tzinfo,
) -> dict[date, list[Slot]]:
    """Return the marked quarters per local calendar day.

    The quarters are ranked over ALL known prices at once, with N cheap and N
    expensive per calendar day. With only today known this marks the day as
    before; once tomorrow's prices are in, a cheap-looking late evening has to
    compete with the night after midnight (issue #7), so charging waits for
    the truly cheapest quarters.
    """
    days: dict[date, list[Slot]] = {}
    slots = to_quarters(parse_prices(attributes))
    for slot in slots:
        days.setdefault(slot.start.astimezone(timezone).date(), []).append(slot)
    marked = mark_slots(slots, cheap_count * len(days), expensive_count * len(days))
    result: dict[date, list[Slot]] = {}
    for slot in marked:
        result.setdefault(slot.start.astimezone(timezone).date(), []).append(slot)
    return result


def slot_at(schedule: Mapping[date, list[Slot]], now: datetime) -> Slot | None:
    """Return the quarter that contains now."""
    for slots in schedule.values():
        for slot in slots:
            if slot.start <= now < slot.end:
                return slot
    return None


def next_start(schedule: Mapping[date, list[Slot]], now: datetime, kind: str) -> datetime | None:
    """Return the start of the next quarter of this kind that has not begun yet."""
    starts = [
        slot.start
        for slots in schedule.values()
        for slot in slots
        if slot.kind == kind and slot.start > now
    ]
    return min(starts) if starts else None
