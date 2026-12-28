"""Random delay of a scenario: per cover, at each takeover of a rule."""
# ruff: noqa: F811 -- fixtures imported from test_coordinator
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.cover_automatic import api
from custom_components.cover_automatic.models import CoverConfig, CoverStatus, Scenario

from .test_coordinator import MockState, coordinator, mock_hass, mock_storage  # noqa: F401

A, B = "cover.a", "cover.b"
UNIFORM = "custom_components.cover_automatic.random_delay.random.uniform"


@pytest.fixture
def house(coordinator, mock_hass, mock_storage):
    """Two open covers following "jour", in a scenario of 60 min."""
    scenario = Scenario(id="vacation", name="Vacances", random_delay=60)
    mock_storage.scenarios = {"vacation": scenario}
    mock_storage.effective_active_scenario = "vacation"
    mock_storage.enabled = True
    mock_storage.covers = {e: CoverConfig(entity_id=e, name=e) for e in (A, B)}
    raws = {e: {"min_position_change": 5, "min_time_between_changes": 300, "last_position_change": None,
                "inverted": False} for e in (A, B)}
    mock_storage.get_cover_raw.side_effect = raws.get
    positions = {A: 100, B: 100}
    mock_hass.states.get.side_effect = lambda e: (
        MockState("open" if positions[e] else "closed", {"current_position": positions[e]}) if e in positions else None)
    clock = {"now": 10000.0}
    draws: list[float] = []

    async def cycle(rule, target, after=60, move=True, **data):
        """One apply cycle; {cover: position} commanded by it (then reached)."""
        clock["now"] += after
        coordinator.data = {"covers": {
            e: {"target_position": target, "matching_rule_id": rule, **data} for e in (A, B)}}
        mock_hass.services.async_call.reset_mock()
        with patch("custom_components.cover_automatic.coordinator_common.time_mod") as time_mod, \
                patch(UNIFORM, side_effect=lambda low, high: draws.pop(0)) as uniform:
            time_mod.monotonic.side_effect = lambda: clock["now"]
            await coordinator.async_apply_positions()
        for call in uniform.call_args_list:
            assert call.args == (0, scenario.random_delay * 60)
        sent = {c.args[2]["entity_id"]: c.args[2]["position"] for c in mock_hass.services.async_call.call_args_list}
        if move:
            positions.update(sent)
        return sent

    for e in (A, B):
        coordinator._cover_states[e] = CoverStatus.AUTO
        coordinator._last_positions[e] = 100
        coordinator._delay_rule = {A: "jour", B: "jour"}
    return SimpleNamespace(cycle=cycle, draws=draws, scenario=scenario, positions=positions, storage=mock_storage)


@pytest.mark.asyncio
async def test_each_cover_has_its_own_delay_at_each_rule(house) -> None:
    house.draws[:] = [300, 1200]
    assert await house.cycle("nuit", 0) == {}
    assert await house.cycle("nuit", 0, after=290) == {}
    assert await house.cycle("nuit", 0, after=10) == {A: 0}
    assert await house.cycle("nuit", 0, after=800) == {}
    assert await house.cycle("nuit", 0, after=100) == {B: 0}
    assert await house.cycle("nuit", 0, after=5000) == {}
    house.draws[:] = [900, 60]  # next rule: drawn again
    assert await house.cycle("jour", 100) == {}
    assert await house.cycle("jour", 100, after=60) == {B: 100}
    assert await house.cycle("jour", 100, after=840) == {A: 100}


@pytest.mark.asyncio
async def test_zero_applies_at_once(house) -> None:
    house.scenario.random_delay = 0
    assert await house.cycle("nuit", 0) == {A: 0, B: 0}


@pytest.mark.asyncio
async def test_rule_ended_before_the_delay(house) -> None:
    house.draws[:] = [3000, 3000, 10, 10]
    assert await house.cycle("nuit", 0) == {}
    assert await house.cycle("jour", 100) == {}
    assert await house.cycle("jour", 100, after=4000) == {}  # already open: no move


@pytest.mark.asyncio
async def test_maximum_lowered_while_waiting(house) -> None:
    house.draws[:] = [3000, 3000]
    assert await house.cycle("nuit", 0) == {}
    house.scenario.random_delay = 5
    assert await house.cycle("nuit", 0) == {}
    assert await house.cycle("nuit", 0, after=300) == {A: 0, B: 0}


@pytest.mark.asyncio
async def test_safety_rule_is_never_delayed(house) -> None:
    assert await house.cycle("incendie", 0, safety=True) == {A: 0, B: 0}
    # Back to the rule after the alarm: at once as well
    assert await house.cycle("jour", 100, after=400) == {A: 100, B: 100}


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [CoverStatus.PAUSED, CoverStatus.LOCKED, CoverStatus.WIND_PROTECTED, CoverStatus.MANUAL])
async def test_return_after_a_pause_or_protection(house, coordinator, status) -> None:
    house.draws[:] = [3000]  # cover B only
    coordinator._cover_states[A] = status
    assert await house.cycle("nuit", 0) == {}
    coordinator._cover_states[A] = CoverStatus.AUTO
    assert await house.cycle("nuit", 0) == {A: 0}


@pytest.mark.asyncio
async def test_automation_switched_on_again(house) -> None:
    house.storage.enabled = False
    assert await house.cycle(None, None) == {}
    house.storage.enabled = True
    assert await house.cycle("nuit", 0) == {A: 0, B: 0}


@pytest.mark.asyncio
async def test_scenario_change_applies_at_once(house, coordinator) -> None:
    house.draws[:] = [3000, 3000]
    assert await house.cycle("nuit", 0) == {}
    coordinator._last_scenario = "everyday"
    coordinator._log_scenario_change()
    assert await house.cycle("nuit", 0) == {A: 0, B: 0}


@pytest.mark.asyncio
async def test_requested_resend_ends_the_wait(house, coordinator) -> None:
    house.draws[:] = [3000, 3000]
    assert await house.cycle("nuit", 0) == {}
    assert coordinator.resend([A])["resent"] == [A]
    assert await house.cycle("nuit", 0) == {A: 0}


@pytest.mark.asyncio
async def test_after_a_restart_a_new_delay_is_drawn(house, coordinator) -> None:
    coordinator._delay_rule = {}
    house.draws[:] = [120, 600]
    assert await house.cycle("nuit", 0) == {}
    assert await house.cycle("nuit", 0, after=120) == {A: 0}


@pytest.mark.asyncio
async def test_manual_move_while_waiting_pauses(house, coordinator) -> None:
    house.draws[:] = [3000, 3000]
    assert await house.cycle("nuit", 0) == {}
    house.positions[A] = 40
    with patch.object(coordinator, "pause_cover") as pause:
        assert await house.cycle("nuit", 0) == {}
    assert [c.args[0].entity_id for c in pause.call_args_list] == [A]


@pytest.mark.asyncio
async def test_lost_command_replaced_by_a_waiting_rule_is_no_manual_move(house, coordinator) -> None:
    house.scenario.random_delay = 0
    assert await house.cycle("film", 0, move=False) == {A: 0, B: 0}  # both commands lost
    house.scenario.random_delay = 60
    house.draws[:] = [300, 300]
    with patch.object(coordinator, "pause_cover") as pause:
        assert await house.cycle("aeration", 50, after=10) == {}  # settling
        assert await house.cycle("aeration", 50, after=100) == {}
        assert await house.cycle("aeration", 50, after=250) == {A: 50, B: 50}
    pause.assert_not_called()


def test_model_keeps_a_valid_value() -> None:
    base = {"id": "x", "name": "X"}
    assert Scenario.from_dict(base).random_delay == 0
    for stored, expected in ((5, 5), ("7", 7), (999, 60), (-3, 0), ("nan", 0), (None, 0), (True, 0)):
        scenario = Scenario.from_dict({**base, "random_delay": stored})
        assert scenario.random_delay == expected
        assert Scenario.from_dict(scenario.to_dict()) == scenario


@pytest.mark.asyncio
async def test_api_stores_the_delay_and_keeps_it() -> None:
    storage = MagicMock(scenarios={}, rules={}, async_add_scenario=AsyncMock())
    coord = MagicMock(async_request_refresh=AsyncMock())
    with patch.object(api, "_build_config_response", return_value={}):
        await api.ws_scenario_add(MagicMock(), MagicMock(), {"id": 1, "name": "V", "random_delay": 60}, storage, coord)
        added = storage.async_add_scenario.call_args.args[0]
        assert added.random_delay == 60
        storage.scenarios = {added.id: added}
        await api.ws_scenario_update(
            MagicMock(), MagicMock(), {"id": 2, "scenario_id": added.id, "name": "W"}, storage, coord)
    assert storage.async_add_scenario.call_args.args[0].random_delay == 60


@pytest.mark.asyncio
async def test_edited_rules_apply_at_once(house, coordinator) -> None:
    coordinator.apply_edits_at_once()
    coordinator._start_delay_cycle()
    assert await house.cycle("nouvelle", 0) == {A: 0, B: 0}
    # Only the first cycle after the edit
    coordinator._start_delay_cycle()
    house.draws[:] = [3000, 3000]
    assert await house.cycle("jour", 100) == {}
    # Another rule edited: the covers already waiting keep waiting
    coordinator.apply_edits_at_once()
    coordinator._start_delay_cycle()
    assert await house.cycle("jour", 100) == {}


@pytest.mark.asyncio
@pytest.mark.parametrize(("fields", "edited"), [({"rules_disabled": []}, True), ({"random_delay": 5}, False)])
async def test_scenario_rule_switch_counts_as_an_edit(fields, edited) -> None:
    storage = MagicMock(scenarios={"v": Scenario(id="v", name="V")}, rules={}, async_add_scenario=AsyncMock())
    coord = MagicMock(async_request_refresh=AsyncMock())
    with patch.object(api, "_build_config_response", return_value={}):
        await api.ws_scenario_update(MagicMock(), MagicMock(), {"id": 1, "scenario_id": "v", **fields}, storage, coord)
    assert coord.apply_edits_at_once.called is edited


@pytest.mark.asyncio
async def test_renamed_rule_keeps_the_wait(house, coordinator) -> None:
    house.draws[:] = [300, 1200]
    assert await house.cycle("nuit", 0) == {}
    coordinator.rename_rule_references("nuit", "soir")
    coordinator.apply_edits_at_once()
    coordinator._start_delay_cycle()
    assert await house.cycle("soir", 0) == {}
    assert await house.cycle("soir", 0, after=240) == {A: 0}


def test_renamed_rule_keeps_the_tilt_followed(coordinator) -> None:
    coordinator._tilt_orders()[A] = {"order": ("nuit", 50), "before": 0, "sent": 1, "rest": 45}
    coordinator.rename_rule_references("nuit", "soir")
    assert coordinator._tilt_orders()[A]["order"] == ("soir", 50)
