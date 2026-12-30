"""Decision logic for the EcoFlow STREAM, free of Home Assistant imports.

Sign conventions (as reported by the official EcoFlow integration):
grid power: + is import, - is export. Battery power: + is charging, - is discharging.

Measured behaviour of the STREAM AC 5000 (firmware 1.1.7.21) this logic relies on:
- A positive battery target is followed within a few watts.
- A negative target, however small, means "cover the house": the battery
  discharges at least that power and more when the house asks for more. With
  export on the meter it does nothing. So -1 W means "follow the house".
- A target of 0 W is NOT idle: with export on the meter the battery charges at
  full power. With import it does nothing.
- There is no battery target that means "do nothing". A limit written as 0
  blocks charging or discharging (measured for each limit on its own), and
  EcoFlow confirmed (Nov 2026) that both limits at 0 W means "do nothing".
  Idle therefore writes both limits as 0. A user measured that idle on the
  inverter control point at 0 W still fed a load on the AC output from the
  battery; with discharging blocked that load should come from the grid.
- Outside idle a limit is never left at 0. "No limit" is the device maximum.
- The control point has to be set to 1 (battery) before the target is written.
"""

from __future__ import annotations

from dataclasses import dataclass

# Modes the user can pick.
MODE_ECOFLOW = "ecoflow"
MODE_IDLE = "idle"
MODE_CHARGE = "charge"
MODE_DISCHARGE_HOUSE = "discharge_house"
MODE_DISCHARGE_GRID = "discharge_grid"
MODE_SOLAR_SURPLUS = "solar_surplus"
MODE_SMART = "smart"
MODE_DYNAMIC_TRADE = "dynamic_trade"
MODE_DYNAMIC_TRADE_HOUSE = "dynamic_trade_house"
MODE_DYNAMIC_HOUSE = "dynamic_house"
MODE_DYNAMIC_HOUSE_EXPENSIVE = "dynamic_house_expensive"
MODE_DYNAMIC_SOLAR = "dynamic_solar"

MODES = [
    MODE_ECOFLOW,
    MODE_IDLE,
    MODE_CHARGE,
    MODE_DISCHARGE_HOUSE,
    MODE_DISCHARGE_GRID,
    MODE_SOLAR_SURPLUS,
    MODE_SMART,
    MODE_DYNAMIC_TRADE,
    MODE_DYNAMIC_TRADE_HOUSE,
    MODE_DYNAMIC_HOUSE,
    MODE_DYNAMIC_HOUSE_EXPENSIVE,
    MODE_DYNAMIC_SOLAR,
]

# Steps: what the battery is actually told to do right now.
STEP_ECOFLOW = "ecoflow"
STEP_IDLE = "idle"
STEP_CHARGE = "charge"
STEP_SOLAR = "solar"
STEP_HOUSE = "house"
STEP_GRID = "grid"

STEPS = [STEP_ECOFLOW, STEP_IDLE, STEP_CHARGE, STEP_SOLAR, STEP_HOUSE, STEP_GRID]

CONTROL_POINT_ECOFLOW = "0"
CONTROL_POINT_BATTERY = "1"

# Since version 1.3.2 the official integration names the control point options
# instead of showing the register values 0-4. Internally the register value is used.
CONTROL_POINT_KEYS = {
    "0": "none",
    "1": "battery_point",
    "2": "meter_point",
    "3": "inverter_point",
    "4": "grid_port_point",
}
_CONTROL_POINT_VALUES = {key: value for value, key in CONTROL_POINT_KEYS.items()}


def control_point_value(option: str | None) -> str | None:
    """Return the register value ("0"-"4") for an option in either naming."""
    if option is None:
        return None
    return _CONTROL_POINT_VALUES.get(option, option)


def control_point_option(value: str, options: list[str] | None) -> str:
    """Return the option to select for a register value, in the naming the entity uses."""
    key = CONTROL_POINT_KEYS.get(value)
    if key is not None and options and key in options:
        return key
    return value

HOUSE_FOLLOW_TARGET = -1  # W; any negative target makes the STREAM cover the house
IDLE_TARGET = 0  # W; with both limits at 0 the target does not matter
IDLE_LIMIT = 0  # W, charge and discharge: both limits at 0 is "do nothing"
SOLAR_MARGIN = 50  # W kept as export so that charging never pulls from the grid
SOLAR_MINIMUM = 100  # W; below this charging on surplus is not worth it
SOLAR_DEADBAND = 40  # W; smaller corrections are not written
LIMIT_TOLERANCE = 100  # W; the device rounds its own maximum, do not chase small differences
DEFAULT_CHARGE_CAPACITY = 2500
DEFAULT_DISCHARGE_CAPACITY = 2685
SETTLE_AFTER_CONTROL_POINT = 3  # s between switching to battery control and writing the target
SETTLE_BEFORE_RELEASE = 2  # s between zeroing the target and handing control back to EcoFlow


@dataclass(frozen=True)
class Inputs:
    """Everything the decision depends on."""

    mode: str
    grid_power: float = 0.0
    battery_power: float = 0.0
    cheap: bool = False
    expensive: bool = False
    charge_power: int = 500
    discharge_power: int = 800
    house_limit: int = 0
    current_target: int = 0
    discharge_capacity: int = DEFAULT_DISCHARGE_CAPACITY


@dataclass(frozen=True)
class Decision:
    """What the STREAM should be told."""

    step: str
    control_point: str
    target: int  # battery target power
    discharge_limit: int
    # True when the limit is a deliberate value that has to be written exactly;
    # False when it is "no limit", where the device maximum may drift a little.
    limit_exact: bool = False
    # None: no charge limit (the device maximum). Otherwise written exactly.
    charge_limit: int | None = None


@dataclass(frozen=True)
class DeviceState:
    """What the STREAM currently reports. None means the value is not readable."""

    control_point: str | None
    target: int | None
    discharge_limit: int | None
    charge_limit: int | None
    charge_capacity: int = DEFAULT_CHARGE_CAPACITY


def solar_target(inputs: Inputs) -> int:
    """Charging power that absorbs the current surplus exactly.

    Measured battery power minus grid power is what the battery could charge with
    without importing. Rounded to 10 W, capped at the charge power setting, zero
    below 100 W, and left alone when the correction would be smaller than 40 W.
    """
    target = round((inputs.battery_power - inputs.grid_power - SOLAR_MARGIN) / 10) * 10
    target = min(max(target, 0), inputs.charge_power)
    if target < SOLAR_MINIMUM:
        return 0
    current = inputs.current_target
    if current >= SOLAR_MINIMUM and abs(target - current) < SOLAR_DEADBAND:
        return current
    return int(target)


def base_step(inputs: Inputs, solar: int) -> str:
    """Translate the chosen mode into a step, before the house-demand check."""
    mode, cheap, expensive = inputs.mode, inputs.cheap, inputs.expensive
    if mode == MODE_IDLE:
        return STEP_IDLE
    if mode == MODE_CHARGE:
        return STEP_CHARGE
    if mode == MODE_DISCHARGE_HOUSE:
        return STEP_HOUSE
    if mode == MODE_DISCHARGE_GRID:
        return STEP_GRID
    if mode == MODE_SOLAR_SURPLUS:
        return STEP_SOLAR
    if mode == MODE_SMART:
        return STEP_SOLAR if solar >= SOLAR_MINIMUM else STEP_HOUSE
    if mode == MODE_DYNAMIC_TRADE:
        return STEP_CHARGE if cheap else (STEP_GRID if expensive else STEP_IDLE)
    if mode == MODE_DYNAMIC_TRADE_HOUSE:
        return STEP_CHARGE if cheap else (STEP_GRID if expensive else STEP_HOUSE)
    if mode == MODE_DYNAMIC_HOUSE:
        return STEP_CHARGE if cheap else STEP_HOUSE
    if mode == MODE_DYNAMIC_HOUSE_EXPENSIVE:
        return STEP_CHARGE if cheap else (STEP_HOUSE if expensive else STEP_IDLE)
    if mode == MODE_DYNAMIC_SOLAR:
        # Charge in cheap quarters, cover the house in expensive ones, and in
        # between store the solar surplus instead of exporting it (issue #5).
        if cheap:
            return STEP_CHARGE
        if expensive:
            return STEP_HOUSE
        return STEP_SOLAR if solar >= SOLAR_MINIMUM else STEP_IDLE
    return STEP_ECOFLOW


def decide(inputs: Inputs) -> Decision:
    """Return the step, control point, target power and discharge limit."""
    solar = solar_target(inputs)
    step = base_step(inputs, solar)

    if step == STEP_CHARGE:
        target = int(inputs.charge_power)
    elif step == STEP_SOLAR:
        target = solar
    elif step == STEP_GRID:
        target = -int(inputs.discharge_power)
    elif step == STEP_HOUSE:
        target = HOUSE_FOLLOW_TARGET
    elif step == STEP_IDLE:
        target = IDLE_TARGET
    else:
        target = 0

    limit_exact = True
    if step == STEP_HOUSE and inputs.house_limit > 0:
        discharge_limit = int(inputs.house_limit)
    elif step == STEP_IDLE:
        discharge_limit = IDLE_LIMIT
    else:
        discharge_limit = int(inputs.discharge_capacity)
        limit_exact = False

    if step == STEP_ECOFLOW:
        control_point = CONTROL_POINT_ECOFLOW
    else:
        control_point = CONTROL_POINT_BATTERY

    return Decision(
        step=step,
        control_point=control_point,
        target=target,
        discharge_limit=discharge_limit,
        limit_exact=limit_exact,
        charge_limit=IDLE_LIMIT if step == STEP_IDLE else None,
    )


# Write actions, in the order they have to be executed.
ACTION_CHARGE_LIMIT = "charge_limit"
ACTION_CONTROL_POINT = "control_point"
ACTION_WAIT = "wait"
ACTION_TARGET = "target"
ACTION_DISCHARGE_LIMIT = "discharge_limit"


def plan_writes(decision: Decision, device: DeviceState) -> list[tuple[str, int | str]]:
    """Return the writes needed to bring the STREAM to the decision, in order.

    Only values that have to change are written.
    """
    actions: list[tuple[str, int | str]] = []
    target_written = False
    taking_control = (
        decision.control_point != CONTROL_POINT_ECOFLOW
        and device.control_point != decision.control_point
    )
    # Under EcoFlow's own control the limits read 0 without blocking anything:
    # "not set" and "set to 0" read the same. Taking control into idle therefore
    # always writes its limits, even when they already read 0.
    force_limits = taking_control and decision.charge_limit is not None

    # Limits first: going idle blocks before anything else changes, and leaving
    # idle lifts the block before the new target is written.
    if decision.charge_limit is not None:
        if force_limits or device.charge_limit != decision.charge_limit:
            actions.append((ACTION_CHARGE_LIMIT, decision.charge_limit))
    elif device.charge_limit == 0:
        # A charge limit of 0 may be a written 0, which blocks charging.
        actions.append((ACTION_CHARGE_LIMIT, int(device.charge_capacity)))

    if device.discharge_limit is None or force_limits:
        limit_off = True
    elif decision.limit_exact:
        limit_off = device.discharge_limit != decision.discharge_limit
    else:
        limit_off = abs(device.discharge_limit - decision.discharge_limit) > LIMIT_TOLERANCE
    if limit_off:
        actions.append((ACTION_DISCHARGE_LIMIT, decision.discharge_limit))

    # Control point before the target: a target written before the switch is ignored.
    if taking_control:
        actions.append((ACTION_CONTROL_POINT, decision.control_point))
        actions.append((ACTION_WAIT, SETTLE_AFTER_CONTROL_POINT))
        actions.append((ACTION_TARGET, decision.target))
        target_written = True

    if not target_written and device.target != decision.target:
        actions.append((ACTION_TARGET, decision.target))

    # Hand control back to EcoFlow only after the target is back at 0.
    if (
        decision.control_point == CONTROL_POINT_ECOFLOW
        and device.control_point != CONTROL_POINT_ECOFLOW
    ):
        actions.append((ACTION_WAIT, SETTLE_BEFORE_RELEASE))
        actions.append((ACTION_CONTROL_POINT, CONTROL_POINT_ECOFLOW))

    return actions
