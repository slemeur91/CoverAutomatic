"""When the rules are evaluated again: no endless loop, no lost or missing request."""
# ruff: noqa: F811 -- pytest fixtures are imported from sibling test modules
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from custom_components.cover_automatic import api, services
from custom_components.cover_automatic.coordinator import CoverAutomaticCoordinator
from custom_components.cover_automatic.engine import RuleEngine
from custom_components.cover_automatic.models import Condition, CoverConfig
from custom_components.cover_automatic.switch import CoverAutomaticAutoSwitch, CoverAutomaticMasterSwitch
from tests.test_coordinator import MockState, coordinator, mock_hass, mock_storage  # noqa: F401


def test_periodic_timer_of_home_assistant_is_kept() -> None:
    """Overriding it made each cycle request the next one, every 10 s, without end."""
    for name in ("_schedule_refresh", "_async_refresh", "_async_unsub_refresh"):
        assert getattr(CoverAutomaticCoordinator, name) is getattr(DataUpdateCoordinator, name)


def test_status_change_keeps_a_requested_refresh(coordinator) -> None:
    coordinator.data = {"covers": {}}
    with patch.object(DataUpdateCoordinator, "async_set_updated_data") as reset:
        coordinator._notify_entities()
    reset.assert_not_called()
    coordinator.async_update_listeners.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("turn", ["async_turn_on", "async_turn_off"])
@pytest.mark.parametrize("master", [True, False])
async def test_switches_apply_at_once(turn, master) -> None:
    coord = MagicMock(async_request_refresh=AsyncMock())
    coord.storage.covers = {"cover.a": CoverConfig(entity_id="cover.a", name="A")}
    coord.storage.async_save = coord.storage.async_add_cover = AsyncMock()
    entity = CoverAutomaticMasterSwitch(coord, "e") if master else CoverAutomaticAutoSwitch(coord, "cover.a", "A")
    entity.async_write_ha_state = MagicMock()
    await getattr(entity, turn)()
    coord.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", [services._handle_resume, services._handle_resume_all])
async def test_resume_services_apply_at_once(handler) -> None:
    coord = MagicMock(async_request_refresh=AsyncMock())
    coord.storage.covers = {"cover.a": MagicMock(), "cover.b": MagicMock()}
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = [MagicMock(runtime_data=MagicMock(coordinator=coord))]
    await handler(hass, MagicMock(data={"entity_id": "cover.a"}))
    coord.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_facade_removal_applies_at_once() -> None:
    coord = MagicMock(async_request_refresh=AsyncMock())
    storage = MagicMock(facades={"south": MagicMock()}, async_remove_facade=AsyncMock())
    with patch.object(api, "_build_config_response", return_value={}):
        await api.ws_facade_delete(MagicMock(), MagicMock(), {"id": 1, "facade_id": "south"}, storage, coord)
    coord.async_request_refresh.assert_awaited_once()


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
@pytest.mark.parametrize("negate", [True, False])
def test_not_a_number_never_meets_a_condition(mock_hass, mock_storage, value, negate) -> None:
    engine = RuleEngine(mock_hass, mock_storage)
    mock_hass.states.get.side_effect = lambda _id: MockState(value)
    for operator in ("above", "below"):
        cond = Condition.from_dict({
            "type": "numeric_state", "negate": negate,
            "params": {"entity_id": "sensor.x", "value": 5, "operator": operator},
        })
        assert engine._evaluate_final(cond, None) is False
