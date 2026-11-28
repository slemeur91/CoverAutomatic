"""Safety rules with manual re-arm (issue slemeur91/CoverAutomatic#4).

The covers a re-arm safety rule took over stay held after its conditions
stop matching, until someone re-arms them; the hold survives a restart.
"""
# ruff: noqa: F811 -- pytest fixtures are imported from sibling test modules
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.cover_automatic.coordinator_common import SAFETY_LATCH_KEY
from custom_components.cover_automatic.engine import RuleEngine
from custom_components.cover_automatic.models import CoverStatus, CoverTarget, Rule
from tests.test_coordinator import (  # noqa: F401 -- pytest fixtures
    coordinator,
    mock_hass,
    mock_storage,
)

SALON, BUREAU = "cover.salon", "cover.bureau"
FIRE = CoverTarget(position=100, rule_id="feu", rule_name="Alarme Incendie", safety=True)
NIGHT = CoverTarget(position=0, rule_id="nuit", rule_name="Fermer la Nuit")


def _rules(manual_rearm=True):
    return {
        "feu": Rule(id="feu", name="Alarme Incendie", priority=90, safety=True,
                    manual_rearm=manual_rearm, target_position=100, cover_ids=[SALON, BUREAU]),
        "nuit": Rule(id="nuit", name="Fermer la Nuit", priority=10, target_position=0),
        "orage": Rule(id="orage", name="Orage", priority=95, safety=True, target_position=50),
    }


@pytest.fixture
def coord(coordinator, mock_storage):
    from custom_components.cover_automatic.models import CoverConfig
    mock_storage.rules = _rules()
    mock_storage.covers = {e: CoverConfig(entity_id=e, name=e) for e in (SALON, BUREAU)}
    mock_storage.get_cover_raw.return_value = {"auto_enabled": True}
    coordinator.log_storage = MagicMock()
    coordinator.engine = MagicMock()
    coordinator.engine._rule_applies_to_cover.side_effect = (
        lambda rule, cover: RuleEngine._rule_applies_to_cover(None, rule, cover)
    )
    coordinator._cover_states[SALON] = CoverStatus.AUTO
    return coordinator


class TestLatch:
    def test_takeover_latches(self, coord) -> None:
        result, blocked = coord._apply_safety_latch(SALON, CoverStatus.AUTO, FIRE)
        assert result is FIRE and blocked is True
        assert coord._latched() == {SALON: "feu"}
        assert coord.log_storage.add_entry.call_args.args[3]["key"] == "safety_latched"

    def test_kept_after_the_alarm(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        result, blocked = coord._apply_safety_latch(SALON, CoverStatus.AUTO, NIGHT)
        assert result.rule_id == "feu" and result.position == 100 and result.safety is True
        assert blocked is False

    def test_kept_with_no_rule_and_paused(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        result, _ = coord._apply_safety_latch(SALON, CoverStatus.PAUSED, None)
        assert result.rule_id == "feu"

    def test_window_lock_keeps_the_hand(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        result, _ = coord._apply_safety_latch(SALON, CoverStatus.LOCKED, None)
        assert result is None
        assert coord._latched() == {SALON: "feu"}

    def test_stronger_safety_rule_wins(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        storm = CoverTarget(position=50, rule_id="orage", rule_name="Orage", safety=True)
        result, _ = coord._apply_safety_latch(SALON, CoverStatus.AUTO, storm)
        assert result is storm
        assert coord._latched() == {SALON: "feu"}

    def test_plain_safety_rule_does_not_latch(self, coord, mock_storage) -> None:
        mock_storage.rules = _rules(manual_rearm=False)
        result, blocked = coord._apply_safety_latch(SALON, CoverStatus.AUTO, FIRE)
        assert result is FIRE and blocked is False
        assert coord._latched() == {}

    def test_dropped_when_the_rule_loses_the_option(self, coord, mock_storage) -> None:
        coord._latched()[SALON] = "feu"
        mock_storage.rules = _rules(manual_rearm=False)
        result, _ = coord._apply_safety_latch(SALON, CoverStatus.AUTO, NIGHT)
        assert result is NIGHT
        assert coord._latched() == {}

    def test_no_new_latch_during_startup_grace(self, coord) -> None:
        result, blocked = coord._apply_safety_latch(SALON, CoverStatus.AUTO, FIRE, in_grace=True)
        assert result is FIRE and blocked is False
        assert coord._latched() == {}

    def test_restored_latch_kept_during_startup_grace(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        result, _ = coord._apply_safety_latch(SALON, CoverStatus.AUTO, NIGHT, in_grace=True)
        assert result.rule_id == "feu"

    def test_dropped_when_the_rule_no_longer_targets_the_cover(self, coord, mock_storage) -> None:
        coord._latched()[SALON] = "feu"
        mock_storage.rules["feu"].cover_ids = [BUREAU]
        result, _ = coord._apply_safety_latch(SALON, CoverStatus.AUTO, NIGHT)
        assert result is NIGHT
        assert coord._latched() == {}

    def test_persisted_and_restored(self, coord, mock_storage) -> None:
        coord._latched()[SALON] = "feu"
        coord._persist_runtime_state()
        assert mock_storage._data[SAFETY_LATCH_KEY] == {SALON: "feu"}
        coord._latched().clear()
        mock_storage._data["covers"] = {SALON: {"status": "auto"}}
        with patch.object(coord, "_persist_runtime_state"):
            coord._restore_cover_states()
        assert coord._latched() == {SALON: "feu"}


class TestRearm:
    def test_refused_while_the_rule_matches(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        coord.data = {"covers": {SALON: {"rearm_blocked": True}}}
        result = coord.rearm()
        assert result == {"rearmed": [], "refused": [SALON]}
        assert coord._latched() == {SALON: "feu"}
        assert coord.log_storage.add_entry.call_args.args[3]["key"] == "safety_rearm_refused"

    def test_back_to_auto(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        coord._cover_states[SALON] = CoverStatus.PAUSED
        coord.data = {"covers": {SALON: {"rearm_blocked": False}}}
        with patch.object(coord, "_schedule_refresh") as refresh:
            result = coord.rearm([SALON])
        assert result == {"rearmed": [SALON], "refused": []}
        assert coord._latched() == {}
        assert coord._cover_states[SALON] == CoverStatus.AUTO
        assert SALON in coord._post_protective_exit
        refresh.assert_called_once()

    def test_manual_when_automation_off(self, coord, mock_storage) -> None:
        coord._latched()[SALON] = "feu"
        mock_storage.get_cover_raw.return_value = {"auto_enabled": False}
        coord.data = {"covers": {}}
        with patch.object(coord, "_schedule_refresh"):
            coord.rearm()
        assert coord._cover_states[SALON] == CoverStatus.MANUAL

    def test_window_lock_kept(self, coord) -> None:
        coord._latched()[SALON] = "feu"
        coord._cover_states[SALON] = CoverStatus.LOCKED
        coord.data = {"covers": {}}
        with patch.object(coord, "_schedule_refresh"):
            coord.rearm()
        assert coord._cover_states[SALON] == CoverStatus.LOCKED
        assert coord._latched() == {}

    def test_only_listed_covers(self, coord) -> None:
        coord._latched().update({SALON: "feu", BUREAU: "feu"})
        coord.data = {"covers": {}}
        with patch.object(coord, "_schedule_refresh"):
            assert coord.rearm([BUREAU, "cover.unknown"])["rearmed"] == [BUREAU]
        assert coord._latched() == {SALON: "feu"}


@pytest.mark.asyncio
async def test_update_cycle_holds_and_reports(coord, mock_storage, mock_hass) -> None:
    """After the alarm: the cover keeps the fire position, re-arm allowed."""
    from custom_components.cover_automatic.models import CoverConfig
    mock_storage.enabled = True
    mock_storage.covers = {SALON: CoverConfig(entity_id=SALON, name="Salon")}
    coord._latched()[SALON] = "feu"
    coord.engine = MagicMock()
    coord.engine.evaluate_cover.side_effect = lambda c, safety_only=False: None if safety_only else NIGHT
    coord.engine.async_prepare_ha_conditions = AsyncMock(return_value=False)
    with patch.object(coord, "_sync_cover_statuses"), patch.object(coord, "_log_scenario_change"), \
            patch.object(coord, "async_apply_positions", AsyncMock()):
        result = await coord._async_update_data()
    data = result["covers"][SALON]
    assert data["matching_rule_id"] == "feu" and data["target_position"] == 100 and data["safety"] is True
    assert data["safety_latched"] == "feu" and data["rearm_blocked"] is False
    assert coord._safety_holds == {SALON: "feu"}
    live = coord.get_cover_live(SALON)
    assert live["safety_latched"] == "feu" and live["rearm_blocked"] is False


class TestModelAndApi:
    def test_only_on_safety_rules(self) -> None:
        assert Rule.from_dict({"id": "r", "name": "R", "manual_rearm": True}).manual_rearm is False
        rule = Rule.from_dict({"id": "r", "name": "R", "safety": True, "manual_rearm": True})
        assert rule.manual_rearm is True and rule.to_dict()["manual_rearm"] is True

    @pytest.mark.asyncio
    async def test_ws_rearm(self) -> None:
        from custom_components.cover_automatic import api
        coordinator = MagicMock()
        coordinator.rearm.return_value = {"rearmed": [SALON], "refused": [BUREAU]}
        coordinator.async_request_refresh = AsyncMock()
        conn = MagicMock()
        with patch.object(api, "_build_config_response", return_value={"covers": {}}):
            await api.ws_cover_rearm(MagicMock(), conn, {"id": 1, "entity_ids": [SALON, BUREAU]},
                                     MagicMock(), coordinator)
        coordinator.rearm.assert_called_once_with([SALON, BUREAU])
        coordinator.async_request_refresh.assert_awaited_once()
        assert conn.send_result.call_args.args[1]["rearm"]["refused"] == [BUREAU]

    @pytest.mark.asyncio
    async def test_service_rearm(self) -> None:
        from custom_components.cover_automatic import services
        coordinator = MagicMock()
        coordinator.storage.covers = {SALON: object()}
        coordinator.rearm.return_value = {"rearmed": [SALON], "refused": []}
        coordinator.async_request_refresh = AsyncMock()
        entries = {"e": SimpleNamespace(coordinator=coordinator)}
        with patch.object(services, "_get_entries", return_value=entries):
            await services._handle_rearm(MagicMock(), SimpleNamespace(data={}))
            coordinator.rearm.assert_called_with(None)
            await services._handle_rearm(MagicMock(), SimpleNamespace(data={"entity_id": [SALON, "cover.x"]}))
            coordinator.rearm.assert_called_with([SALON])

    @pytest.mark.asyncio
    async def test_button_and_binary_sensor(self) -> None:
        from custom_components.cover_automatic.binary_sensor import SafetyRearmBinarySensor
        from custom_components.cover_automatic.button import RearmAllButton
        coordinator = MagicMock()
        coordinator._latched.return_value = {SALON: "feu"}
        coordinator.storage.covers = {SALON: SimpleNamespace(name="Salon")}
        coordinator.rearm.return_value = {"rearmed": [SALON], "refused": []}
        coordinator.async_request_refresh = AsyncMock()
        sensor = SafetyRearmBinarySensor(coordinator, "e1")
        assert sensor.is_on is True
        assert sensor.extra_state_attributes == {"count": 1, "covers": ["Salon"], "entity_ids": [SALON]}
        await RearmAllButton(coordinator, "e1").async_press()
        coordinator.rearm.assert_called_once_with()
        coordinator.async_request_refresh.assert_awaited_once()

    def test_status_sensor_shows_safety(self) -> None:
        from custom_components.cover_automatic.sensor import CoverAutomaticStatusSensor
        coordinator = MagicMock()
        coordinator.is_safety_latched.return_value = True
        sensor = CoverAutomaticStatusSensor.__new__(CoverAutomaticStatusSensor)
        sensor.coordinator = coordinator
        sensor._cover_entity_id = SALON
        assert sensor.native_value == "safety" and sensor.icon == "mdi:shield-alert"
        assert "safety" in sensor.options
