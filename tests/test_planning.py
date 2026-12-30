"""The price plan."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.ecoflow_stream_control import planning

TZ = ZoneInfo("Europe/Amsterdam")
DAY = datetime(2026, 11, 13, tzinfo=TZ)


def quarters(prices, day=DAY, as_text=True):
    entries = []
    for index, price in enumerate(prices):
        start = day + index * planning.QUARTER
        end = start + planning.QUARTER
        entries.append(
            {"start": start.isoformat() if as_text else start, "end": end.isoformat() if as_text else end, "value": price}
        )
    return entries


def kinds(slots):
    return [slot.kind[0] for slot in slots]


def test_cheapest_and_most_expensive_quarters_are_marked():
    attributes = {"raw_today": quarters([5, 1, 9, 3, 7, 2])}
    schedule = planning.build_schedule(attributes, 2, 2, TZ)
    assert kinds(schedule[DAY.date()]) == ["n", "c", "e", "n", "e", "c"]


def test_today_and_tomorrow_are_ranked_together():
    # One cheap and one expensive quarter per day, picked over both days at
    # once: the two cheapest land on today, the two most expensive on tomorrow.
    tomorrow = DAY + timedelta(days=1)
    attributes = {"raw_today": quarters([1, 2, 3, 4]), "raw_tomorrow": quarters([40, 30, 20, 10], tomorrow)}
    schedule = planning.build_schedule(attributes, 1, 1, TZ)
    assert kinds(schedule[DAY.date()]) == ["c", "c", "n", "n"]
    assert kinds(schedule[tomorrow.date()]) == ["e", "e", "n", "n"]


def test_a_cheap_looking_evening_loses_to_the_night_after_midnight():
    # Issue #7: around 23:00 the prices were the cheapest of that day, but the
    # night after midnight was cheaper still. Once tomorrow is known, the
    # night wins and the late evening stays unmarked.
    tomorrow = DAY + timedelta(days=1)
    attributes = {
        "raw_today": quarters([50, 60, 30, 31], DAY + timedelta(hours=22)),
        "raw_tomorrow": quarters([20, 21, 55, 65], tomorrow),
    }
    schedule = planning.build_schedule(attributes, 1, 1, TZ)
    assert kinds(schedule[DAY.date()]) == ["n", "e", "n", "n"]
    assert kinds(schedule[tomorrow.date()]) == ["c", "c", "n", "e"]


def test_datetime_objects_work_like_text():
    schedule = planning.build_schedule({"raw_today": quarters([3, 1, 2], as_text=False)}, 1, 1, TZ)
    assert kinds(schedule[DAY.date()]) == ["e", "c", "n"]


def test_hourly_prices_are_split_into_quarters():
    entries = [
        {"time": (DAY + timedelta(hours=hour)).isoformat(), "price": price}
        for hour, price in enumerate([0.30, 0.10, 0.20])
    ]
    schedule = planning.build_schedule({"prices_today": entries}, 4, 4, TZ)
    assert kinds(schedule[DAY.date()]) == ["e"] * 4 + ["c"] * 4 + ["n"] * 4


def test_a_quarter_is_never_both_and_cheap_wins():
    schedule = planning.build_schedule({"raw_today": quarters([1, 2, 3, 4])}, 3, 3, TZ)
    assert kinds(schedule[DAY.date()]) == ["c", "c", "c", "e"]


def test_equal_prices_pick_the_earliest_quarter():
    schedule = planning.build_schedule({"raw_today": quarters([5, 5, 5, 5])}, 1, 1, TZ)
    assert kinds(schedule[DAY.date()]) == ["c", "e", "n", "n"]


def test_negative_prices_are_the_cheapest():
    schedule = planning.build_schedule({"raw_today": quarters([0.1, -0.05, 0.0])}, 1, 0, TZ)
    assert kinds(schedule[DAY.date()]) == ["n", "c", "n"]


def test_zero_quarters_marks_nothing():
    schedule = planning.build_schedule({"raw_today": quarters([1, 2, 3])}, 0, 0, TZ)
    assert kinds(schedule[DAY.date()]) == ["n", "n", "n"]


def test_other_attributes_and_broken_entries_are_ignored():
    attributes = {
        "unit": "EUR/kWh",
        "average": 12.5,
        "raw_today": [*quarters([2, 1]), {"start": "nonsense", "value": 1}, {"start": DAY.isoformat()}, "text"],
        "raw_tomorrow": [],
    }
    schedule = planning.build_schedule(attributes, 1, 0, TZ)
    assert kinds(schedule[DAY.date()]) == ["n", "c"]


def test_sensor_without_prices_gives_an_empty_plan():
    assert planning.build_schedule({"friendly_name": "Price"}, 8, 8, TZ) == {}


def test_slot_at_and_next_start():
    schedule = planning.build_schedule({"raw_today": quarters([5, 1, 9, 3])}, 1, 1, TZ)
    now = DAY + timedelta(minutes=20)
    assert planning.slot_at(schedule, now).kind == planning.KIND_CHEAP
    assert planning.slot_at(schedule, DAY + timedelta(hours=5)) is None
    assert planning.next_start(schedule, now, planning.KIND_EXPENSIVE) == DAY + timedelta(minutes=30)
    assert planning.next_start(schedule, now, planning.KIND_CHEAP) is None


def test_frank_quarter_prices_blocks_are_read():
    """Frank Quarter Prices: from/till and total_price_eur_kwh, next to the components."""
    blocks = []
    for index, total in enumerate([0.31, 0.22, 0.40]):
        start = DAY + index * planning.QUARTER
        blocks.append(
            {
                "from": start.isoformat(),
                "till": (start + planning.QUARTER).isoformat(),
                "market_price": total - 0.2,
                "market_price_tax": 0.01,
                "sourcing_markup_price": 0.02,
                "energy_tax_price": 0.1,
                "total_price_eur_kwh": total,
                "duration_minutes": 15,
            }
        )
    attributes = {"prices": blocks, "cheapest_block": blocks[1], "average_price": 0.31}
    schedule = planning.build_schedule(attributes, 1, 1, TZ)
    assert kinds(schedule[DAY.date()]) == ["n", "c", "e"]
    assert [slot.price for slot in schedule[DAY.date()]] == [0.31, 0.22, 0.40]


def test_zonneplan_forecast_is_read():
    """Zonneplan (fsaris): hourly entries with datetime and electricity_price in 1e-7 EUR/kWh."""
    entries = []
    for index, price in enumerate([2500000, 1200000, 4100000]):
        start = DAY + index * timedelta(hours=1)
        entries.append(
            {
                "start_date": start.isoformat(),
                "datetime": start.astimezone(ZoneInfo("UTC")).isoformat(),
                "electricity_price": price,
                "electricity_price_excl_tax": price - 900000,
                "sustainability_score": 400,
                "tariff_group": "normal",
            }
        )
    schedule = planning.build_schedule({"forecast": entries}, 4, 4, TZ)
    kinds_of_day = kinds(schedule[DAY.date()])
    assert len(kinds_of_day) == 12  # three hours, split into quarters
    assert kinds_of_day == ["n"] * 4 + ["c"] * 4 + ["e"] * 4
    assert schedule[DAY.date()][4].price == 1200000


def test_epexprijzen_entries_are_read():
    """epexprijzen.nl (hanzwo): today/tomorrow lists with t (ISO UTC, Z) and price."""
    entries = []
    for index, price in enumerate([0.25, 0.12, 0.41]):
        start = (DAY + index * timedelta(hours=1)).astimezone(ZoneInfo("UTC"))
        entries.append({"t": start.isoformat().replace("+00:00", "Z"), "price": price})
    schedule = planning.build_schedule({"today": entries, "tomorrow": None}, 4, 4, TZ)
    kinds_of_day = kinds(schedule[DAY.date()])
    assert kinds_of_day == ["n"] * 4 + ["c"] * 4 + ["e"] * 4
