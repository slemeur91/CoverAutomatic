"""Status changes while a cover is still travelling on our own command."""
# ruff: noqa: F811 -- fixtures imported from test_coordinator
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.cover_automatic.models import CoverConfig, CoverStatus

from .test_coordinator import MockState, coordinator, mock_hass, mock_storage  # noqa: F401

E, W = "cover.t", "binary_sensor.w"
TIME = "custom_components.cover_automatic.coordinator_common.time_mod"


@pytest.fixture(params=[False, True], ids=["normal", "inverted"])
def travel(request, coordinator, mock_hass, mock_storage):
    """Cover just commanded by a rule; positions on the rules' scale."""
    inverted = request.param
    raw = {"lock_sensor": None, "vent_sensor": None, "lock_position": 100, "vent_position": 30, "inverted": inverted,
           "min_position_change": 5, "min_time_between_changes": 300, "last_position_change": None,
           "auto_enabled": True}
    mock_storage.get_cover_raw.side_effect = lambda e: raw if e == E else None
    mock_storage._data = {"covers": {E: raw}}
    mock_storage.covers = {E: CoverConfig(entity_id=E, name="T", inverted=inverted)}
    mock_storage.enabled = True
    coordinator._cover_states[E] = CoverStatus.AUTO
    states = {W: MockState("off")}
    mock_hass.states.get.side_effect = states.get
    to_raw = (lambda p: 100 - p) if inverted else (lambda p: p)

    def report(position, state="open"):
        states[E] = MockState(state, {"current_position": to_raw(position)})

    def commanded(position):
        coordinator._last_positions[E] = coordinator._last_sent_target[E] = to_raw(position)
        coordinator._last_command_time[E] = 1000.0
        coordinator._pending_settle.add(E)

    def window(key):
        raw[key] = W
        states[W] = MockState("on")
        lock, vent = ([E], []) if key == "lock_sensor" else ([], [E])
        coordinator._handle_contact_sensor_change(W, lock, vent, MockState("off"), MockState("on"))

    def sent():
        return [to_raw(c.args[2]["position"]) for c in mock_hass.services.async_call.call_args_list]

    async def after_travel(position, target, rule="r"):
        """Apply cycle once the settle time is over."""
        report(position)
        time_mod.monotonic.return_value = 1100.0
        coordinator.data = {"covers": {E: {"target_position": target, "matching_rule_id": rule}}}
        with patch.object(coordinator, "pause_cover") as pause:
            await coordinator.async_apply_positions()
        return pause.called

    with patch(TIME) as time_mod:
        time_mod.monotonic.return_value = 1005.0
        yield SimpleNamespace(report=report, commanded=commanded, window=window, sent=sent, raw=raw,
                              after_travel=after_travel, expected=lambda: to_raw(coordinator._last_positions[E]))


@pytest.mark.parametrize("position", [100, 60])
def test_window_opened_while_closing_reopens_the_cover(travel, coordinator, position) -> None:
    travel.report(position)  # still the start position, or half-way
    travel.commanded(0)
    travel.window("lock_sensor")
    assert coordinator._cover_states[E] == CoverStatus.LOCKED
    assert travel.sent() == [100]


def test_window_opened_with_keep_position_sends_nothing(travel) -> None:
    travel.raw["lock_hold_position"] = True
    travel.report(100)
    travel.commanded(0)
    travel.window("lock_sensor")
    assert travel.sent() == []


def test_window_opened_on_a_still_cover_is_kept_in_place(travel) -> None:
    travel.report(100)
    travel.window("lock_sensor")
    assert travel.sent() == []


@pytest.mark.asyncio
async def test_window_tilted_while_closing_stops_at_the_vent_position(travel, coordinator) -> None:
    travel.report(100)
    travel.commanded(0)
    travel.window("vent_sensor")
    assert coordinator._cover_states[E] == CoverStatus.VENTING
    assert travel.sent() == [30]
    assert not await travel.after_travel(30, 0)
    assert travel.sent() == [30]


@pytest.mark.asyncio
async def test_window_tilted_while_opening_does_not_stop_the_cover(travel) -> None:
    travel.report(0)
    travel.commanded(100)
    travel.window("vent_sensor")
    assert travel.sent() == []
    assert travel.expected() == 100
    assert not await travel.after_travel(100, 100)


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["open", "closing"])
async def test_resume_during_our_move_does_not_pause(travel, coordinator, state) -> None:
    travel.report(100, state)
    travel.commanded(0)
    coordinator.resume_cover(E)
    assert travel.expected() == 0
    assert not await travel.after_travel(0, 0)


def test_resume_of_a_still_cover_takes_its_position(travel, coordinator) -> None:
    travel.report(40)
    coordinator._last_positions[E] = 0
    coordinator._cover_states[E] = CoverStatus.PAUSED
    coordinator.resume_cover(E)
    assert travel.expected() == 40


def _moved(travel, coordinator, mock_hass, *steps) -> None:
    """Successive reports (position, state) of the cover, through the state handler."""
    for position, state in steps:
        old = mock_hass.states.get(E)
        travel.report(position, state)
        coordinator._handle_cover_state_change(E, old, mock_hass.states.get(E))


# On the rules' scale: closing for a normal cover, commanded from 100 to 0
@pytest.mark.asyncio
@pytest.mark.parametrize("steps", [
    [(50, None), (0, None), (70, None)],  # closed, then opened by hand
    [(50, None), (70, None)],  # turned back on the way
    [(50, "down"), (50, None)],  # stopped on the way
    [(50, "down"), (55, "up")],  # still opening by hand
])
async def test_resume_after_a_move_by_hand_follows_the_position(travel, coordinator, mock_hass, steps) -> None:
    inverted = travel.raw["inverted"]
    states = {None: "open", "down": "opening" if inverted else "closing", "up": "closing" if inverted else "opening"}
    travel.report(100)
    travel.commanded(0)
    coordinator._cover_states[E] = CoverStatus.PAUSED
    _moved(travel, coordinator, mock_hass, *[(p, states[s]) for p, s in steps])
    coordinator.resume_cover(E)
    last = steps[-1][0]
    assert travel.expected() == last
    assert not await travel.after_travel(last, last)


@pytest.mark.parametrize("steps", [
    [(80, None), (40, None)],  # gateway without opening / closing
    [(60, "down"), (60, None), (40, "down")],  # short stop, on its way again
])
def test_resume_on_the_way_keeps_the_command(travel, coordinator, mock_hass, steps) -> None:
    down = "opening" if travel.raw["inverted"] else "closing"
    travel.report(100)
    travel.commanded(0)
    coordinator._cover_states[E] = CoverStatus.PAUSED
    _moved(travel, coordinator, mock_hass, *[(p, down if s else "open") for p, s in steps])
    coordinator.resume_cover(E)
    assert travel.expected() == 0
