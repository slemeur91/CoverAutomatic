"""Covers that do not report their real position (option always_send, service resend)."""
# ruff: noqa: F811 -- fixtures imported from test_coordinator
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.cover_automatic import api, services
from custom_components.cover_automatic.models import CoverConfig, CoverStatus

from .test_coordinator import MockState, coordinator, mock_hass, mock_storage  # noqa: F401

E = "cover.salon"


def _position(call):
    """Raw position asked by a service call (option on: end stops by open / close)."""
    return {"open_cover": 100, "close_cover": 0}.get(call.args[1], call.args[2].get("position"))


@pytest.fixture
def cover(coordinator, mock_hass, mock_storage):
    """Cover Home Assistant believes closed, with the option, in AUTO."""
    raw = {"min_position_change": 5, "min_time_between_changes": 300, "last_position_change": None,
           "inverted": False, "always_send": True}
    mock_storage.covers = {E: CoverConfig(entity_id=E, name="Salon", always_send=True)}
    mock_storage.get_cover_raw.side_effect = lambda e: raw
    mock_storage.enabled = True
    coordinator._cover_states[E] = CoverStatus.AUTO
    coordinator.log_storage = MagicMock()
    position = {"value": 0}
    mock_hass.states.get.side_effect = lambda e: (
        MockState("closed", {"current_position": position["value"]}) if e == E else None)
    clock = {"now": 1000.0}

    async def cycle(rule, target, **data):
        """One apply cycle long after the previous one; commands sent by it."""
        clock["now"] += 500
        coordinator.data = {"covers": {E: {"target_position": target, "matching_rule_id": rule, **data}}}
        mock_hass.services.async_call.reset_mock()
        with patch("custom_components.cover_automatic.coordinator_common.time_mod") as time_mod:
            time_mod.monotonic.side_effect = lambda: clock["now"]
            await coordinator.async_apply_positions()
        return [_position(c) for c in mock_hass.services.async_call.call_args_list]

    return SimpleNamespace(raw=raw, position=position, cycle=cycle)


@pytest.mark.asyncio
async def test_sent_once_per_rule_change(cover, coordinator) -> None:
    assert await cover.cycle("soir", 0) == []  # first order seen: no move at startup
    assert await cover.cycle("nuit", 0) == [0]
    entry = coordinator.log_storage.add_entry.call_args.args
    assert entry[3]["key"] == "position_resent" and entry[3]["to"] == 0
    assert await cover.cycle("nuit", 0) == []  # never at every cycle
    assert await cover.cycle("nuit", 0) == []


@pytest.mark.asyncio
async def test_off_by_default(cover) -> None:
    cover.raw.pop("always_send")
    assert await cover.cycle("soir", 0) == []
    assert await cover.cycle("nuit", 0) == []
    # Enabled later: does not move the cover by itself
    cover.raw["always_send"] = True
    assert await cover.cycle("nuit", 0) == []
    assert await cover.cycle("soir", 0) == [0]


@pytest.mark.asyncio
async def test_small_change_is_sent(cover) -> None:
    """The minimum change is measured from a position that may be wrong."""
    cover.position["value"] = 3
    await cover.cycle("soir", 5)
    assert await cover.cycle("nuit", 5) == [5]


@pytest.mark.asyncio
async def test_sent_after_rules_stopped_driving(cover) -> None:
    await cover.cycle("nuit", 0)
    assert await cover.cycle(None, None) == []
    assert await cover.cycle("nuit", 0) == [0]


@pytest.mark.parametrize("status", [CoverStatus.PAUSED, CoverStatus.LOCKED, CoverStatus.WIND_PROTECTED,
                                    CoverStatus.MANUAL])
@pytest.mark.asyncio
async def test_held_then_sent(cover, coordinator, status) -> None:
    await cover.cycle("nuit", 0)
    coordinator._cover_states[E] = status
    assert await cover.cycle("nuit", 0) == []
    coordinator._cover_states[E] = CoverStatus.AUTO
    assert await cover.cycle("nuit", 0) == [0]
    assert await cover.cycle("nuit", 0) == []


@pytest.mark.asyncio
async def test_short_episodes_between_two_cycles(cover, coordinator) -> None:
    await cover.cycle("nuit", 0)
    coordinator._post_protective_exit.add(E)  # window opened and closed again
    assert await cover.cycle("nuit", 0) == [0]
    coordinator._cover_states[E] = CoverStatus.PAUSED
    with patch.object(coordinator, "_wind_applies", return_value=False):
        coordinator.resume_cover(E)
    assert await cover.cycle("nuit", 0) == [0]


@pytest.mark.asyncio
@pytest.mark.parametrize("before", [CoverStatus.AUTO, CoverStatus.LOCKED])
async def test_vent_position_sent_once(cover, coordinator, mock_hass, before) -> None:
    """The vent opens: its position is sent by the sensor handler only."""
    cover.raw["vent_position"] = 30
    await cover.cycle("nuit", 0)
    coordinator._cover_states[E] = before
    await cover.cycle("nuit", 0)
    coordinator._enter_venting(E, cover.raw, "vent open")
    assert mock_hass.services.async_call.call_args.args[2]["position"] == 30
    coordinator._last_command_time[E] = 0.0  # real clock there, test clock in cycle()
    cover.position["value"] = 30
    assert await cover.cycle("nuit", 0) == []
    assert await cover.cycle("matin", 0) == [30]  # rule change while venting
    assert await cover.cycle("jour", 100) == [100]


@pytest.mark.asyncio
async def test_unknown_window_still_blocks(cover, coordinator) -> None:
    """Believed closed, the cover may be open: not closed on a window maybe open."""
    cover.raw.update(lock_sensor="binary_sensor.fenetre", lock_position=100)
    await cover.cycle("soir", 0)
    with patch.object(coordinator, "_is_sensor_unknown", return_value=True):
        assert await cover.cycle("nuit", 0) == []
    assert await cover.cycle("nuit", 0) == [0]  # sent once the sensor is back


@pytest.mark.asyncio
async def test_inverted_cover(cover, coordinator) -> None:
    cover.raw["inverted"] = True
    cover.position["value"] = 100
    await cover.cycle("soir", 0)
    assert await cover.cycle("nuit", 0) == [100]


@pytest.mark.asyncio
async def test_rule_rename_is_no_change(cover, coordinator) -> None:
    await cover.cycle("nuit", 0)
    coordinator.rename_rule_references("nuit", "nuit_2")
    assert await cover.cycle("nuit_2", 0) == []


@pytest.mark.asyncio
async def test_resend_on_request(cover, coordinator) -> None:
    """On request, also without the option; once."""
    cover.raw["always_send"] = False
    await cover.cycle("nuit", 0)
    assert coordinator.resend([E, "cover.inconnu"]) == {"resent": [E], "refused": []}
    assert await cover.cycle("nuit", 0) == [0]
    assert await cover.cycle("nuit", 0) == []


@pytest.mark.asyncio
async def test_resend_refused_and_default_targets(cover, coordinator, mock_storage) -> None:
    await cover.cycle("nuit", 0)
    coordinator._cover_states[E] = CoverStatus.PAUSED
    assert coordinator.resend() == {"resent": [], "refused": [E]}
    # A request still waiting when the cover is paused is dropped
    coordinator._cover_states[E] = CoverStatus.AUTO
    coordinator.resend()
    coordinator._cover_states[E] = CoverStatus.PAUSED
    await cover.cycle("nuit", 0)
    assert not coordinator._resend_requested
    coordinator._cover_states[E] = CoverStatus.AUTO
    mock_storage.covers[E].always_send = False
    assert coordinator.resend() == {"resent": [], "refused": []}


@pytest.mark.parametrize(("option", "features", "position", "service"), [
    (True, 15, 0, "close_cover"),
    (True, 15, 100, "open_cover"),
    (True, None, 0, "close_cover"),
    (True, 15, 50, "set_cover_position"),
    (True, 4, 0, "set_cover_position"),  # no open / close command
    (False, 15, 0, "set_cover_position"),
    (False, 3, 0, "close_cover"),  # open / close only
])
def test_end_stops_by_open_close(cover, coordinator, mock_hass, option, features, position, service) -> None:
    """Integrations may ignore a position they believe reached, not open / close."""
    cover.raw["always_send"] = option
    attributes = {"current_position": 0} | ({} if features is None else {"supported_features": features})
    mock_hass.states.get.side_effect = lambda e: MockState("closed", attributes)
    mock_hass.services.async_call = MagicMock()
    coordinator._position_call(E, position)
    domain, called, data = mock_hass.services.async_call.call_args.args
    assert (domain, called) == ("cover", service)
    assert data.get("position") == (position if service == "set_cover_position" else None)


@pytest.mark.asyncio
async def test_request_never_sent_later(cover, coordinator, mock_hass) -> None:
    """Cover unavailable or window state unknown: the request is refused or dropped."""
    cover.raw.update(always_send=False, lock_sensor="binary_sensor.fenetre", lock_position=100)
    await cover.cycle("nuit", 0)
    ready = mock_hass.states.get.side_effect
    mock_hass.states.get.side_effect = lambda e: MockState("unavailable")
    assert coordinator.resend([E]) == {"resent": [], "refused": [E]}
    mock_hass.states.get.side_effect = ready
    with patch.object(coordinator, "_is_sensor_unknown", return_value=False):
        coordinator.resend([E])
        mock_hass.states.get.side_effect = lambda e: MockState("unavailable")
        assert await cover.cycle("nuit", 0) == []
        mock_hass.states.get.side_effect = ready
        assert await cover.cycle("nuit", 0) == []
    coordinator.resend([E])
    with patch.object(coordinator, "_is_sensor_unknown", return_value=True):
        assert await cover.cycle("nuit", 0) == []
    with patch.object(coordinator, "_is_sensor_unknown", return_value=False):
        assert await cover.cycle("nuit", 0) == []


@pytest.mark.parametrize("option", [True, False])
def test_option_given_to_the_card(option) -> None:
    from custom_components.cover_automatic.sensor import CoverAutomaticStatusSensor

    coordinator = MagicMock()
    coordinator.storage.covers = {E: CoverConfig(entity_id=E, name="S", always_send=option)}
    coordinator.get_cover_live.return_value = {}
    coordinator.get_live_facade_data.return_value = {}
    coordinator.storage.get_cover_raw.return_value = {}
    sensor = CoverAutomaticStatusSensor.__new__(CoverAutomaticStatusSensor)
    sensor.coordinator, sensor._cover_entity_id, sensor.hass = coordinator, E, None
    assert sensor.extra_state_attributes["always_send"] is option


def test_model_round_trip() -> None:
    assert CoverConfig.from_dict({"entity_id": E, "name": "S"}).always_send is False
    assert CoverConfig.from_dict({"entity_id": E, "name": "S", "always_send": True}).to_dict()["always_send"] is True


@pytest.mark.asyncio
async def test_ws_and_service() -> None:
    coordinator = MagicMock()
    coordinator.resend.return_value = {"resent": [E], "refused": []}
    coordinator.async_request_refresh = AsyncMock()
    conn = MagicMock()
    with patch.object(api, "_build_config_response", return_value={}):
        await api.ws_cover_resend(MagicMock(), conn, {"id": 1, "entity_id": E}, MagicMock(), coordinator)
    coordinator.resend.assert_called_once_with([E])
    assert conn.send_result.call_args.args[1]["resend"]["resent"] == [E]
    with patch.object(api, "_build_config_response", return_value={}):
        await api.ws_cover_resend(MagicMock(), conn, {"id": 2}, MagicMock(), coordinator)
    coordinator.resend.assert_called_with(None)
    with patch.object(services, "_get_entries", return_value={"e": SimpleNamespace(coordinator=coordinator)}):
        await services._handle_resend(MagicMock(), SimpleNamespace(data={}))
    coordinator.resend.assert_called_with(None)
    assert coordinator.async_request_refresh.await_count == 3


class TestTiltOfTheRule:
    """Slats away from the tilt of the rule: not commanded at every cycle."""

    E = "cover.slats"

    def _run(self, coordinator, reads, order=("r", 50), start=1000.0):
        """One cycle every 10 s; reads: raw tilt read at each cycle. Returns the cycles that send."""
        sent = []
        with patch("custom_components.cover_automatic.coordinator_common.time_mod") as clock, \
                patch.object(coordinator, "_settle_time", return_value=30):
            for i, read in enumerate(reads):
                clock.monotonic.return_value = start + 10 * i
                if coordinator._tilt_to_send(self.E, order, read):
                    coordinator._last_command_time[self.E] = start + 10 * i
                    sent.append(i)
        return sent

    def test_slats_stopping_a_little_off(self, coordinator) -> None:
        assert self._run(coordinator, [0] + [45] * 60) == [0]

    def test_no_reaction_sent_again_twice(self, coordinator) -> None:
        assert self._run(coordinator, [0] * 60) == [0, 3, 6]

    def test_new_tilt_new_rule_or_moved_slats(self, coordinator) -> None:
        self._run(coordinator, [0] + [45] * 6)
        assert self._run(coordinator, [45], ("r", 70), 2000.0) == [0]
        self._run(coordinator, [65] * 6, ("r", 70), 2030.0)
        assert self._run(coordinator, [65], ("other", 70), 3000.0) == [0]
        self._run(coordinator, [65] * 12, ("other", 70), 3010.0)
        assert self._run(coordinator, [20], ("other", 70), 4000.0) == [0]

    def test_forgotten_when_the_rules_no_longer_drive_the_cover(self, coordinator) -> None:
        self._run(coordinator, [0] + [45] * 6)
        coordinator._release_order(self.E)
        assert self._run(coordinator, [45], start=2000.0) == [0]
