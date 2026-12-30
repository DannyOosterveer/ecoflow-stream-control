"""The decision logic, walked through a day: night, sunrise, clouds, cheap and expensive quarters."""

import pytest

from custom_components.ecoflow_stream_control import logic
from custom_components.ecoflow_stream_control.logic import (
    Decision,
    DeviceState,
    Inputs,
    decide,
    plan_writes,
    solar_target,
)

CAPACITY = 2686

# (description, inputs, expected step, expected target, expected discharge limit)
SITUATIONS = [
    ("EcoFlow itself hands control back",
     dict(mode="ecoflow", grid_power=300), "ecoflow", 0, CAPACITY),
    ("Idle blocks charging and discharging: both limits at 0",
     dict(mode="idle", grid_power=450), "idle", 0, 0),
    ("Charge uses the charge power setting",
     dict(mode="charge", charge_power=700), "charge", 700, CAPACITY),
    ("Discharge to grid uses the discharge power setting",
     dict(mode="discharge_grid", discharge_power=800), "grid", -800, CAPACITY),
    ("Night, house asks 450 W: follow the house",
     dict(mode="discharge_house", grid_power=450, battery_power=0), "house", -1, CAPACITY),
    ("Night, already discharging, house still asks 300 W: keep following",
     dict(mode="discharge_house", grid_power=0, battery_power=-300, current_target=-1), "house", -1, CAPACITY),
    ("Follow the house with a limit: the limit becomes the discharge limit",
     dict(mode="discharge_house", grid_power=900, house_limit=400), "house", -1, 400),
    ("A small house demand is followed too: there is no minimum discharge any more",
     dict(mode="discharge_house", grid_power=100, battery_power=0), "house", -1, CAPACITY),
    ("While discharging, 60 W of demand is enough to continue",
     dict(mode="discharge_house", grid_power=-40, battery_power=-100, current_target=-1), "house", -1, CAPACITY),
    ("Sun comes up while following the house: -1 W does nothing on export, so stay",
     dict(mode="discharge_house", grid_power=-130, battery_power=-1, current_target=-1), "house", -1, CAPACITY),
    ("The house limit stays in place while there is no demand",
     dict(mode="discharge_house", grid_power=-300, battery_power=0, house_limit=400), "house", -1, 400),
    ("Solar surplus, 600 W exported: charge with 550 W",
     dict(mode="solar_surplus", grid_power=-600, battery_power=0, charge_power=2000), "solar", 550, CAPACITY),
    ("Solar surplus, charging 550 W and still 300 W exported: raise to 800 W",
     dict(mode="solar_surplus", grid_power=-300, battery_power=550, current_target=550, charge_power=2000), "solar", 800, CAPACITY),
    ("Solar surplus, small change: target is left alone",
     dict(mode="solar_surplus", grid_power=-70, battery_power=550, current_target=550, charge_power=2000), "solar", 550, CAPACITY),
    ("Cloud while charging on surplus: importing 300 W, lower to 200 W",
     dict(mode="solar_surplus", grid_power=300, battery_power=550, current_target=550, charge_power=2000), "solar", 200, CAPACITY),
    ("Thick cloud: nothing left, target 0",
     dict(mode="solar_surplus", grid_power=600, battery_power=550, current_target=550, charge_power=2000), "solar", 0, CAPACITY),
    ("Solar surplus is capped at the charge power setting",
     dict(mode="solar_surplus", grid_power=-3000, battery_power=0, charge_power=1200), "solar", 1200, CAPACITY),
    ("Smart with surplus: charge on the surplus",
     dict(mode="smart", grid_power=-500, battery_power=0, charge_power=2000), "solar", 450, CAPACITY),
    ("Smart at night: follow the house",
     dict(mode="smart", grid_power=400, battery_power=0, charge_power=2000), "house", -1, CAPACITY),
    ("Smart with a tiny surplus: follow the house, which does nothing on export",
     dict(mode="smart", grid_power=-80, battery_power=0, charge_power=2000), "house", -1, CAPACITY),
    ("Dynamic trading, cheap quarter: charge",
     dict(mode="dynamic_trade", cheap=True, charge_power=1500), "charge", 1500, CAPACITY),
    ("Dynamic trading, expensive quarter: discharge to grid",
     dict(mode="dynamic_trade", expensive=True, discharge_power=800), "grid", -800, CAPACITY),
    ("Dynamic trading, ordinary quarter: idle even when the house asks",
     dict(mode="dynamic_trade", grid_power=500), "idle", 0, 0),
    ("Dynamic trading + house, ordinary quarter: follow the house",
     dict(mode="dynamic_trade_house", grid_power=500), "house", -1, CAPACITY),
    ("Dynamic trading + house, expensive quarter: discharge to grid",
     dict(mode="dynamic_trade_house", expensive=True, grid_power=500), "grid", -800, CAPACITY),
    ("Dynamic + house, cheap quarter: charge",
     dict(mode="dynamic_house", cheap=True, grid_power=500), "charge", 500, CAPACITY),
    ("Dynamic + house, expensive quarter: follow the house, no export",
     dict(mode="dynamic_house", expensive=True, grid_power=500), "house", -1, CAPACITY),
    ("Dynamic + house in expensive hours, ordinary quarter: idle",
     dict(mode="dynamic_house_expensive", grid_power=500), "idle", 0, 0),
    ("Dynamic + house in expensive hours, expensive quarter: follow the house",
     dict(mode="dynamic_house_expensive", expensive=True, grid_power=500, house_limit=600), "house", -1, 600),
    ("Dynamic + house in expensive hours, expensive but no demand: still follow the house",
     dict(mode="dynamic_house_expensive", expensive=True, grid_power=-200), "house", -1, CAPACITY),
    ("Dynamic + solar, cheap quarter: charge",
     dict(mode="dynamic_solar", cheap=True, grid_power=500), "charge", 500, CAPACITY),
    ("Dynamic + solar, expensive quarter: follow the house",
     dict(mode="dynamic_solar", expensive=True, grid_power=500), "house", -1, CAPACITY),
    ("Dynamic + solar, ordinary quarter with surplus: charge on the surplus",
     dict(mode="dynamic_solar", grid_power=-600, battery_power=0, charge_power=2000), "solar", 550, CAPACITY),
    ("Dynamic + solar, ordinary quarter while charging on surplus: keep following it",
     dict(mode="dynamic_solar", grid_power=-300, battery_power=550, current_target=550, charge_power=2000), "solar", 800, CAPACITY),
    ("Dynamic + solar, ordinary quarter with a tiny surplus: idle",
     dict(mode="dynamic_solar", grid_power=-80, battery_power=0, charge_power=2000), "idle", 0, 0),
    ("Dynamic + solar, ordinary quarter at night: idle",
     dict(mode="dynamic_solar", grid_power=400, battery_power=0), "idle", 0, 0),
    ("Cheap wins when a quarter would be both",
     dict(mode="dynamic_trade", cheap=True, expensive=True), "charge", 500, CAPACITY),
    ("Unknown mode falls back to EcoFlow itself",
     dict(mode="something_else"), "ecoflow", 0, CAPACITY),
]


@pytest.mark.parametrize(
    ("values", "step", "target", "limit"),
    [pytest.param(*situation[1:], id=situation[0]) for situation in SITUATIONS],
)
def test_decide(values, step, target, limit):
    decision = decide(Inputs(discharge_capacity=CAPACITY, **values))
    assert (decision.step, decision.target, decision.discharge_limit) == (step, target, limit)
    assert decision.control_point == ("0" if step == "ecoflow" else "1")
    assert decision.charge_limit == (0 if step == "idle" else None)


def test_every_mode_is_handled():
    for mode in logic.MODES:
        assert decide(Inputs(mode=mode)).step in logic.STEPS


def test_solar_target_ignores_a_non_charging_current_target():
    # Coming from "follow the house" (-100 W) must not be mistaken for a held target.
    assert solar_target(Inputs(mode="solar_surplus", grid_power=-200, current_target=-1, charge_power=2000)) == 150


def test_only_idle_sets_a_limit_of_zero():
    for mode in logic.MODES:
        for house_limit in (0, 400):
            decision = decide(Inputs(mode=mode, grid_power=500, house_limit=house_limit))
            if decision.step != "idle":
                assert decision.discharge_limit > 0
                assert decision.charge_limit is None


# Writes

IDLE = Decision("idle", "1", 0, 0, True, 0)
CHARGE = Decision("charge", "1", 500, CAPACITY)


def device(**changes):
    values = dict(control_point="1", target=0, discharge_limit=0, charge_limit=0, charge_capacity=2500)
    values.update(changes)
    return DeviceState(**values)


def test_a_battery_target_of_zero_comes_with_blocked_charging():
    # 0 W charges at full power as soon as the meter shows export, unless charging is blocked.
    for mode in logic.MODES:
        for cheap, expensive in ((False, False), (True, False), (False, True)):
            decision = decide(Inputs(mode=mode, cheap=cheap, expensive=expensive, grid_power=500))
            if decision.target == 0 and decision.control_point == "1":
                assert decision.step == "solar" or decision.charge_limit == 0


def test_idle_is_both_limits_at_zero_on_the_battery_control_point():
    decision = decide(Inputs(mode="idle", grid_power=-500))
    assert (decision.control_point, decision.target) == ("1", 0)
    assert (decision.charge_limit, decision.discharge_limit, decision.limit_exact) == (0, 0, True)


def test_nothing_is_written_when_nothing_changes():
    assert plan_writes(IDLE, device()) == []


def test_control_point_goes_first_then_the_target():
    assert plan_writes(CHARGE, device(control_point="0", discharge_limit=CAPACITY, charge_limit=2500)) == [
        ("control_point", "1"),
        ("wait", 3),
        ("target", 500),
    ]


def test_leaving_idle_lifts_both_limits_before_the_target():
    assert plan_writes(Decision("grid", "1", -800, CAPACITY), device()) == [
        ("charge_limit", 2500),
        ("discharge_limit", CAPACITY),
        ("target", -800),
    ]


def test_going_idle_blocks_both_limits_before_the_target():
    assert plan_writes(IDLE, device(target=-800, discharge_limit=CAPACITY, charge_limit=2500)) == [
        ("charge_limit", 0),
        ("discharge_limit", 0),
        ("target", 0),
    ]


def test_going_idle_from_ecoflow_blocks_before_taking_control():
    state = device(control_point="0", target=0, discharge_limit=CAPACITY, charge_limit=2500)
    assert plan_writes(IDLE, state) == [
        ("charge_limit", 0),
        ("discharge_limit", 0),
        ("control_point", "1"),
        ("wait", 3),
        ("target", 0),
    ]


def test_going_idle_from_ecoflow_writes_limits_that_already_read_zero():
    # EcoFlow's own control reads 0/0 for "not set"; that does not block anything.
    state = device(control_point="0", target=0, discharge_limit=0, charge_limit=0)
    assert plan_writes(IDLE, state) == [
        ("charge_limit", 0),
        ("discharge_limit", 0),
        ("control_point", "1"),
        ("wait", 3),
        ("target", 0),
    ]


def test_going_idle_from_the_inverter_idle_of_0_1_3():
    state = device(control_point="3", target=0, discharge_limit=CAPACITY, charge_limit=2500)
    assert plan_writes(IDLE, state) == [
        ("charge_limit", 0),
        ("discharge_limit", 0),
        ("control_point", "1"),
        ("wait", 3),
        ("target", 0),
    ]


def test_handing_back_to_ecoflow_restores_the_limit_and_zeroes_the_target_first():
    decision = Decision("ecoflow", "0", 0, CAPACITY)
    assert plan_writes(decision, device(target=-1)) == [
        ("charge_limit", 2500),
        ("discharge_limit", CAPACITY),
        ("target", 0),
        ("wait", 2),
        ("control_point", "0"),
    ]


def test_a_charge_limit_of_zero_is_replaced_by_the_device_maximum():
    assert plan_writes(CHARGE, device(target=500, discharge_limit=CAPACITY)) == [("charge_limit", 2500)]


def test_small_differences_in_the_device_maximum_are_not_chased():
    assert plan_writes(CHARGE, device(target=500, discharge_limit=CAPACITY - 69, charge_limit=2500)) == []


def test_house_limit_is_written_exactly():
    house = Decision("house", "1", -1, 450, True)
    assert plan_writes(house, device(target=-1, discharge_limit=400, charge_limit=2500)) == [("discharge_limit", 450)]


def test_only_idle_writes_a_zero_limit():
    for mode in logic.MODES:
        decision = decide(Inputs(mode=mode, grid_power=500))
        for action, value in plan_writes(decision, device(control_point="0", discharge_limit=0, charge_limit=0)):
            if action in ("discharge_limit", "charge_limit"):
                assert value > 0 or decision.step == "idle"


def test_control_point_names_and_values_both_work():
    assert logic.control_point_value("battery_point") == "1"
    assert logic.control_point_value("none") == "0"
    assert logic.control_point_value("1") == "1"
    assert logic.control_point_value(None) is None
    named = list(logic.CONTROL_POINT_KEYS.values())
    assert logic.control_point_option("1", named) == "battery_point"
    assert logic.control_point_option("0", named) == "none"
    assert logic.control_point_option("1", ["0", "1", "2", "3", "4"]) == "1"
    assert logic.control_point_option("1", None) == "1"


def test_surplus_after_idle_lifts_the_limits_before_charging():
    # Dynamic + solar: an ordinary quarter goes from idle (both limits 0) to charging on surplus.
    solar = Decision("solar", "1", 550, CAPACITY)
    assert plan_writes(solar, device()) == [
        ("charge_limit", 2500),
        ("discharge_limit", CAPACITY),
        ("target", 550),
    ]
