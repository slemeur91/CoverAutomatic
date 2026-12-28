"""Lost commands of the protections (window lock, venting, wind) are sent again."""
# ruff: noqa: F811 -- fixtures imported from test_coordinator
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from custom_components.cover_automatic.models import CoverConfig, CoverStatus

from .test_coordinator import MockState, coordinator, mock_hass, mock_storage  # noqa: F401

E, W = "cover.t", "binary_sensor.w"
TIME = "custom_components.cover_automatic.coordinator_common.time_mod"


@pytest.fixture
def house(coordinator, mock_hass, mock_storage):
    """One closed cover; its commands are lost unless a test moves it."""
    raw = {"lock_sensor": None, "vent_sensor": None, "lock_position": 100, "vent_position": 30, "inverted": False,
           "min_position_change": 5, "min_time_between_changes": 0, "last_position_change": None, "auto_enabled": True}
    mock_storage.get_cover_raw.side_effect = lambda e: raw if e == E else None
    mock_storage._data = {"covers": {E: raw}}
    mock_storage.covers = {E: CoverConfig(entity_id=E, name="T")}
    mock_storage.enabled = True
    mock_storage.command_stagger = 0
    mock_storage.wind_position = 100
    coordinator._cover_states[E] = CoverStatus.AUTO
    coordinator._last_positions[E] = 0
    coordinator.log_storage = MagicMock()
    states = {W: MockState("off"), E: MockState("closed", {"current_position": 0})}
    mock_hass.states.get.side_effect = states.get
    mock_hass.async_create_task = MagicMock()
    sent: list[int] = []
    coordinator._position_call = lambda e, p: sent.append(p)

    async def send(e, p):
        sent.append(p)

    coordinator._async_send_position = send

    def report(position, state=None):
        old, states[E] = states[E], MockState(state or ("open" if position else "closed"), {"current_position": position})
        coordinator._handle_cover_state_change(E, old, states[E])

    def window(key, is_open=True):
        raw[key] = W
        old, states[W] = states[W], MockState("on" if is_open else "off")
        lock, vent = ([E], []) if key == "lock_sensor" else ([], [E])
        coordinator._handle_contact_sensor_change(W, lock, vent, old, states[W])

    async def cycle(target=0, seconds=40, rule="r"):
        clock.monotonic.return_value += seconds
        coordinator.data = {"covers": {E: {"target_position": target, "matching_rule_id": rule}}}
        with patch.object(coordinator, "pause_cover") as pause:
            await coordinator.async_apply_positions()
        assert not pause.called
        got = sent[:]
        sent.clear()
        return got

    with patch(TIME) as clock:
        clock.monotonic.return_value = 1000.0
        coordinator._startup_time = 0.0
        yield SimpleNamespace(raw=raw, states=states, sent=sent, report=report, window=window, cycle=cycle,
                              clock=clock)


@pytest.mark.asyncio
@pytest.mark.parametrize(("sensor", "target"), [("lock_sensor", 100), ("vent_sensor", 30)])
async def test_lost_window_command_sent_again_twice(house, coordinator, sensor, target) -> None:
    house.window(sensor)
    assert house.sent == [target]
    house.sent.clear()
    assert await house.cycle(None, 10) == []  # still in the settle time
    with patch.object(coordinator, "_log_protection") as log:
        assert await house.cycle(None) == [target]
        assert await house.cycle(None) == [target]
        assert await house.cycle(None) == []
    assert [c.args[1] for c in log.call_args_list] == ["protection_resent", "protection_resent", "protection_failed"]
    assert await house.cycle(None) == []
    assert coordinator._cover_states[E] in (CoverStatus.LOCKED, CoverStatus.VENTING)


@pytest.mark.asyncio
async def test_resend_that_works_is_the_last_one(house) -> None:
    house.window("lock_sensor")
    house.sent.clear()
    assert await house.cycle() == [100]
    house.report(50, "opening")
    house.report(100)
    assert await house.cycle() == []
    assert await house.cycle() == []


@pytest.mark.asyncio
async def test_report_after_the_settle_time_sends_it_again(house) -> None:
    """The state handler may see the lost command before the apply cycle."""
    house.window("lock_sensor")
    house.sent.clear()
    house.clock.monotonic.return_value += 40
    house.report(0)
    assert house.sent == [100]


@pytest.mark.asyncio
async def test_closing_cover_that_missed_the_lock_command(house, coordinator) -> None:
    """It finished the move of its rule: closed in front of the open window."""
    coordinator._last_positions[E] = 100
    house.report(100)
    assert await house.cycle(0) == [0]
    house.window("lock_sensor")
    assert house.sent == [100]
    house.sent.clear()
    house.report(50, "closing")
    house.report(0)
    assert await house.cycle(0) == [100]


@pytest.mark.asyncio
async def test_moved_by_hand_is_not_overridden(house) -> None:
    house.window("lock_sensor")
    house.sent.clear()
    house.report(40, "opening")
    house.report(20, "closing")
    house.report(0)
    assert await house.cycle() == []
    assert await house.cycle() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("sensor", ["lock_sensor", "vent_sensor"])
@pytest.mark.parametrize("target", [0, 50])
async def test_window_closed_meanwhile_is_no_manual_move(house, coordinator, sensor, target) -> None:
    house.window(sensor)
    house.sent.clear()
    house.window(sensor, False)
    assert await house.cycle(target) + await house.cycle(target, 10) == ([target] if target else [])
    assert coordinator._cover_states[E] == CoverStatus.AUTO


@pytest.mark.asyncio
async def test_rule_above_the_vent_position_replaces_the_lost_command(house) -> None:
    house.window("vent_sensor")
    house.sent.clear()
    await house.cycle(0, 5)
    assert await house.cycle(80) + await house.cycle(80, 10) == [80]


@pytest.mark.asyncio
async def test_paused_cover_gets_its_vent_command_again(house, coordinator) -> None:
    coordinator._cover_states[E] = CoverStatus.PAUSED
    house.window("vent_sensor")
    house.sent.clear()
    assert await house.cycle() == [30]
    assert coordinator._cover_states[E] == CoverStatus.PAUSED


@pytest.mark.asyncio
async def test_tilt_sent_again_with_the_position(house, coordinator) -> None:
    house.raw.update(supports_tilt=True, lock_tilt_position=80)
    with patch.object(coordinator, "_schedule_tilt") as tilt:
        house.window("lock_sensor")
        await house.cycle()
    assert [c.args[1] for c in tilt.call_args_list] == [80, 80]


@pytest.mark.asyncio
async def test_lost_wind_command(house, coordinator) -> None:
    coordinator._cover_states[E] = CoverStatus.WIND_PROTECTED
    coordinator._wind_protected = True
    coordinator._expect_protective_move(E, 100)
    # Still waiting for its turn (stagger): not lost
    waiting = MagicMock()
    waiting.done.return_value = False
    coordinator._wind_task_set().add(waiting)
    assert await house.cycle() == []
    waiting.done.return_value = True
    assert await house.cycle() == [100]


@pytest.mark.asyncio
async def test_cover_with_a_safety_rule_follows_it(house, coordinator) -> None:
    coordinator._cover_states[E] = CoverStatus.WIND_PROTECTED
    coordinator._expect_protective_move(E, 100)
    coordinator._safety_holds[E] = "fire"
    assert coordinator._protection_wanted(E, 100) is False


@pytest.mark.asyncio
async def test_sent_again_after_a_reload(house, coordinator) -> None:
    """Option "reload the integration": the rules do not command a locked cover."""
    house.window("lock_sensor")
    house.sent.clear()

    def ask(entity_id, *_):
        coordinator._runtime_dict("_reload_waiting")[entity_id] = "x"
        return True

    with patch.object(coordinator, "_request_reload", side_effect=ask):
        assert await house.cycle() == []
    assert await house.cycle() == []
    coordinator._runtime_dict("_reload_waiting").clear()
    coordinator._resync_after_reload(E)
    assert house.sent == [100]


@pytest.mark.asyncio
async def test_no_travel_time_learned_from_a_protection(house, mock_storage) -> None:
    house.window("lock_sensor")
    house.clock.monotonic.return_value += 8
    house.report(100)
    mock_storage.update_cover_measured_travel.assert_not_called()


@pytest.mark.asyncio
async def test_unavailable_cover_gets_the_command_when_it_is_back(house, coordinator) -> None:
    house.states[E] = MockState("unavailable")
    house.window("lock_sensor")
    house.sent.clear()
    assert await house.cycle() == []
    house.report(0)
    assert house.sent == [100]


@pytest.mark.asyncio
@pytest.mark.parametrize("inverted", [False, True])
@pytest.mark.parametrize("sensor", ["lock_sensor", "vent_sensor"])
async def test_never_lowered_on_an_open_window(house, coordinator, sensor, inverted) -> None:
    """Back above the asked position: nothing to send, no pause."""
    house.raw.update(lock_position=50, inverted=inverted)
    house.states[E] = MockState("unavailable")
    house.window(sensor)
    house.sent.clear()
    house.report(20 if inverted else 80)
    assert house.sent == []
    assert await house.cycle(None) + await house.cycle(None) == []


@pytest.mark.asyncio
async def test_opening_cover_that_missed_a_lower_lock_position(house, coordinator) -> None:
    """Its rule opened it above the lock position: not lowered afterwards."""
    house.raw["lock_position"] = 50
    assert await house.cycle(100) == [100]
    house.window("lock_sensor")
    house.sent.clear()
    house.report(50, "opening")
    house.report(100)
    assert await house.cycle(100) + await house.cycle(100) == []


@pytest.mark.asyncio
async def test_lost_during_startup(house, coordinator) -> None:
    house.window("lock_sensor")
    house.sent.clear()
    coordinator._resync_expected_positions()
    assert await house.cycle() == [100]


def test_moved_during_startup_takes_its_position(house, coordinator) -> None:
    house.window("vent_sensor")
    house.report(70)
    coordinator._resync_expected_positions()
    assert coordinator._last_positions[E] == 70


@pytest.mark.asyncio
async def test_dead_cover_is_left_alone_under_a_rule(house, coordinator) -> None:
    house.window("vent_sensor")
    house.sent.clear()
    got = [await house.cycle(0) for _ in range(8)]
    assert got == [[30], [30], *[[]] * 6]
    assert coordinator._cover_states[E] == CoverStatus.VENTING
    # Another rule position: tried again
    assert await house.cycle(80) == [80]


@pytest.mark.asyncio
async def test_given_up_until_a_resend_or_the_window(house, coordinator) -> None:
    house.window("vent_sensor")
    for _ in range(4):
        await house.cycle(0)
    assert await house.cycle(0) == []
    coordinator._runtime_set("_resend_requested").add(E)
    assert await house.cycle(0) == [30]
    # The resend is lost as well; then the window is closed and tilted again
    house.window("vent_sensor", False)
    assert await house.cycle(0) == []
    house.window("vent_sensor")
    assert house.sent == [30]


@pytest.mark.asyncio
async def test_lost_closing_command_and_window_sensor_unavailable(house, coordinator) -> None:
    """Possibly open window: not closed, not paused, closed once the sensor is back."""
    house.raw["lock_sensor"] = W
    house.states[E] = MockState("open", {"current_position": 100})
    coordinator._last_positions[E] = 100
    assert await house.cycle(0) == [0]
    house.states[W] = MockState("unavailable")
    assert await house.cycle(0) + await house.cycle(0) == []
    assert coordinator._cover_states[E] == CoverStatus.AUTO
    house.states[W] = MockState("off")
    assert await house.cycle(0) == [0]
