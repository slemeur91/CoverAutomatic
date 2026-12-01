"""How a pause ends: duration, next rule change, or whichever comes first."""
# ruff: noqa: F811 -- pytest fixtures are imported from sibling test modules
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.cover_automatic import coordinator_common as common
from custom_components.cover_automatic import ha_condition as hac
from custom_components.cover_automatic.engine import RuleEngine
from custom_components.cover_automatic.models import (
    Condition,
    ConditionType,
    CoverConfig,
    CoverStatus,
    Rule,
)
from custom_components.cover_automatic.pause import pause_running
from custom_components.cover_automatic.storage import (
    SETTING_VALIDATORS,
    CoverAutomaticStorage,
    _coerce_setting,
)
from tests.test_coordinator import (  # noqa: F401 -- pytest fixtures
    coordinator,
    mock_hass,
    mock_storage,
)

SALON = "cover.salon"


def _cover(**kw) -> CoverConfig:
    return CoverConfig(entity_id=SALON, name="Salon", **kw)


@pytest.fixture
def coord(coordinator, mock_storage):
    raw = {"entity_id": SALON, "name": "Salon"}
    mock_storage._data["covers"] = {SALON: raw}
    mock_storage.get_cover_raw.side_effect = lambda e: mock_storage._data["covers"].get(e)

    def update(entity_id, status, pause_until=None, pause_rule=None):
        raw.update(status=status, pause_until=pause_until, pause_rule=pause_rule)

    mock_storage.update_cover_status.side_effect = update
    mock_storage.pause_duration = 10
    mock_storage.pause_end_mode = "duration"
    mock_storage.rules = {}
    coordinator.async_set_updated_data = MagicMock()
    coordinator._update_last_position_from_state = MagicMock()
    coordinator._logbook = MagicMock()
    coordinator._paused_at = {}
    coordinator.engine = MagicMock()
    coordinator.engine.longest_duration.return_value = 0.0
    coordinator.winner = lambda rule_id: setattr(
        coordinator.engine.evaluate_cover, "return_value",
        SimpleNamespace(rule_id=rule_id) if rule_id else None)
    coordinator.raw = raw
    coordinator.winner("jour")
    return coordinator


class TestStart:
    @pytest.mark.parametrize(("mode", "timed", "rule"), [
        ("duration", True, None), ("rule", False, "jour"), ("first", True, "jour"),
    ])
    def test_stored_end(self, coord, mock_storage, mode, timed, rule) -> None:
        mock_storage.pause_end_mode = mode
        coord.pause_cover(_cover())
        assert (coord.raw["pause_until"] is not None) is timed
        assert coord.raw["pause_rule"] == rule

    def test_cover_setting_wins(self, coord, mock_storage) -> None:
        mock_storage.pause_end_mode = "rule"
        coord.pause_cover(_cover(pause_end_mode="duration"))
        assert coord.raw["pause_until"] and coord.raw["pause_rule"] is None

    def test_no_winning_rule(self, coord) -> None:
        coord.winner(None)
        coord.pause_cover(_cover(pause_end_mode="rule"))
        assert coord.raw["pause_rule"] == ""
        assert coord._end_pause_on_rule_change(_cover()) is False
        coord.winner("nuit")
        assert coord._end_pause_on_rule_change(_cover()) is True

    def test_resume_clears_both(self, coord) -> None:
        coord.pause_cover(_cover(pause_end_mode="first"))
        coord.resume_cover(SALON)
        assert coord.raw["pause_until"] is None and coord.raw["pause_rule"] is None


class TestEnd:
    @pytest.mark.parametrize("mode", ["rule", "first"])
    @pytest.mark.parametrize("winner", ["nuit", None])
    def test_rule_change_ends_at_once(self, coord, mode, winner) -> None:
        coord.pause_cover(_cover(pause_end_mode=mode))
        assert coord._end_pause_on_rule_change(_cover()) is False  # same rule
        coord.winner(winner)
        assert coord._end_pause_on_rule_change(_cover()) is True
        assert coord._cover_states[SALON] == CoverStatus.AUTO
        assert coord.raw["status"] == "auto" and coord.raw["pause_rule"] is None
        coord._update_last_position_from_state.assert_called_with(SALON)
        coord.engine.evaluate_cover.assert_called_with(_cover(), skip_safety=True)

    def test_duration_only_ignores_rule_changes(self, coord) -> None:
        coord.pause_cover(_cover())
        coord.winner("nuit")
        assert coord._end_pause_on_rule_change(_cover()) is False

    def test_setting_changed_meanwhile(self, coord, mock_storage) -> None:
        coord.pause_cover(_cover())
        mock_storage.pause_end_mode = "rule"
        coord.winner("nuit")
        assert coord._end_pause_on_rule_change(_cover()) is False

    def test_vent_sensor_open(self, coord) -> None:
        coord.pause_cover(_cover(pause_end_mode="rule"))
        coord._is_sensor_open = MagicMock(return_value=True)
        coord._enter_venting = MagicMock()
        coord.winner("nuit")
        assert coord._end_pause_on_rule_change(_cover()) is True
        coord._enter_venting.assert_called_once()

    def test_waits_for_the_cover_to_be_still(self, coord, mock_hass) -> None:
        """A move during the pause must not turn into a new pause on the new rule."""
        coord.pause_cover(_cover(pause_end_mode="rule"))
        coord.winner("nuit")
        mock_hass.states.get.side_effect = lambda e: SimpleNamespace(state="opening", attributes={})
        assert coord._end_pause_on_rule_change(_cover()) is False
        mock_hass.states.get.side_effect = lambda e: SimpleNamespace(state="open", attributes={})
        # Covers that do not report opening/closing: last position change
        coord._runtime_dict("_position_changed_at")[SALON] = common.time_mod.monotonic()
        assert coord._end_pause_on_rule_change(_cover()) is False
        assert coord.raw["pause_rule"] == "jour"
        coord._runtime_dict("_position_changed_at")[SALON] -= common.SETTLE_TIME + 1
        assert coord._end_pause_on_rule_change(_cover()) is True

    def test_waits_for_the_durations_after_a_restart(self, coord) -> None:
        coord.raw.update(status="paused", pause_rule="jour")
        coord._cover_states[SALON] = CoverStatus.PAUSED
        coord.engine.longest_duration.return_value = 600.0
        coord._startup_time = 0.0
        coord.winner("nuit")
        with patch.object(common.time_mod, "monotonic", return_value=779.0):
            assert coord._end_pause_on_rule_change(_cover()) is False
        with patch.object(common.time_mod, "monotonic", return_value=780.0):
            assert coord._end_pause_on_rule_change(_cover()) is True


class TestCycle:
    @pytest.fixture
    def cycle(self, coord, mock_storage):
        mock_storage.covers = {SALON: _cover()}
        mock_storage.facades = {}
        mock_storage.enabled = True
        coord._follow_ha_names = MagicMock()
        coord._sync_cover_statuses = MagicMock()
        coord._log_scenario_change = MagicMock()
        coord._resume_on_match = MagicMock(return_value=False)
        coord.async_apply_positions = AsyncMock()
        coord._ha_stopping = False
        coord.engine.async_prepare_ha_conditions = AsyncMock(return_value=False)
        coord.winner = lambda rule_id: setattr(
            coord.engine.evaluate_cover, "return_value",
            SimpleNamespace(rule_id=rule_id, rule_name=rule_id, position=0,
                            tilt_position=None, safety=False))
        coord.winner("jour")
        coord.pause_cover(_cover(pause_end_mode="rule"))
        coord.winner("nuit")
        return coord

    @pytest.mark.asyncio
    async def test_new_rule_applies_in_the_same_cycle(self, cycle) -> None:
        live = (await cycle._async_update_data())["covers"][SALON]
        assert (live["status"], live["matching_rule_id"]) == ("auto", "nuit")
        cycle._resume_on_match.assert_not_called()
        cycle.async_apply_positions.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_startup_grace_keeps_the_pause(self, cycle) -> None:
        cycle._startup_time = common.time_mod.monotonic()
        live = (await cycle._async_update_data())["covers"][SALON]
        assert (live["status"], cycle.raw["pause_rule"]) == ("paused", "jour")


@pytest.mark.parametrize(("raw", "running"), [
    ({}, False),
    ({"pause_until": 1.0}, False),
    ({"pause_until": 9e12}, True),
    ({"pause_rule": ""}, True),
    ({"pause_rule": "jour"}, True),
    ({"pause_until": 1.0, "pause_rule": "jour"}, False),  # maximum reached
    ({"pause_until": 9e12, "pause_rule": "jour"}, True),
])
def test_restored_after_a_restart(raw, running) -> None:
    assert pause_running(raw) is running


@pytest.mark.parametrize(("end", "status"), [
    ({"pause_until": None, "pause_rule": "jour"}, CoverStatus.PAUSED),
    ({"pause_until": None, "pause_rule": ""}, CoverStatus.PAUSED),
    ({"pause_until": 1.0, "pause_rule": "jour"}, CoverStatus.AUTO),
    ({"pause_until": None, "pause_rule": None}, CoverStatus.AUTO),
])
def test_startup_restores_the_pause(coord, mock_storage, end, status) -> None:
    mock_storage.wind_sensor = None
    coord.raw.update(status="paused", **end)
    coord._persist_runtime_state = MagicMock()
    coord._restore_cover_states()
    assert coord._cover_states[SALON] == status
    assert coord.raw["pause_rule"] == (end["pause_rule"] if status == CoverStatus.PAUSED else None)


class TestEngine:
    @staticmethod
    def _engine(*rules):
        storage = MagicMock()
        storage.rules = {r.id: r for r in rules}
        storage.scenarios = {}
        return RuleEngine(MagicMock(), storage)

    def test_skip_safety(self) -> None:
        feu = Rule(id="feu", name="Feu", priority=100, safety=True, cover_ids=[SALON])
        jour = Rule(id="jour", name="Jour", cover_ids=[SALON])
        engine = self._engine(feu, jour)
        with patch.object(engine, "_rule_active_in_scenario", return_value=True):
            assert engine.evaluate_cover(_cover()).rule_id == "feu"
            assert engine.evaluate_cover(_cover(), safety_only=True).rule_id == "feu"
            assert engine.evaluate_cover(_cover(), skip_safety=True).rule_id == "jour"

    def test_longest_duration(self) -> None:
        def rule(rid, minutes, **kw):
            return Rule(id=rid, name=rid, conditions=[
                Condition(type=ConditionType.ROOM_OCCUPIED, params={"for_minutes": minutes})],
                **{"cover_ids": [SALON], **kw})
        ha = Rule(id="ha", name="ha", cover_ids=[SALON], conditions=[
            Condition(type=ConditionType.HA_CONDITION, params={"config": {
                "condition": "state", "for": {"minutes": 20}}})])
        engine = self._engine(
            rule("a", 10), ha, rule("off", 50, enabled=False), rule("safe", 60, safety=True),
            rule("other", 70, cover_ids=["cover.bureau"]))
        with patch.object(engine, "_rule_active_in_scenario", return_value=True):
            assert engine.longest_duration(_cover()) == 1200
            assert self._engine().longest_duration(_cover()) == 0


@pytest.mark.parametrize(("config", "seconds"), [
    (None, 0), ({"condition": "state"}, 0),
    ({"for": "00:15:00"}, 900), ({"for": 30}, 30),
    ({"for": "{{ 5 }}"}, 0), ({"for": None}, 0),
    ({"condition": "and", "conditions": [{"for": {"minutes": 2}}, {"not": [{"for": {"hours": 1}}]}]}, 3600),
])
def test_longest_for(config, seconds) -> None:
    assert hac.longest_for(config) == seconds


class TestStorage:
    @pytest.fixture
    def storage(self):
        with patch("custom_components.cover_automatic.storage.Store"):
            st = CoverAutomaticStorage(MagicMock())
        st.async_save = AsyncMock()
        st._schedule_save = MagicMock()
        st._data = {
            "facades": {}, "scenarios": {}, "rules": {"jour": Rule(id="jour", name="Jour").to_dict()},
            "covers": {SALON: _cover().to_dict()},
        }
        return st

    def test_default_and_bounds(self, storage) -> None:
        assert storage.pause_end_mode == "duration"
        storage._data["pause_end_mode"] = "???"
        assert storage.pause_end_mode == "duration"
        assert _coerce_setting("pause_end_mode", "first") == "first"
        assert _coerce_setting("pause_end_mode", "x") not in ("x", "duration")
        assert SETTING_VALIDATORS["pause_duration"](1440) == 1440

    def test_status_change_clears_the_rule(self, storage) -> None:
        storage.update_cover_status(SALON, "paused", None, "jour")
        assert storage.covers[SALON].pause_rule == "jour"
        storage.update_cover_status(SALON, "auto")
        assert storage.covers[SALON].pause_rule is None

    @pytest.mark.asyncio
    async def test_rename_keeps_the_pause(self, storage) -> None:
        storage.update_cover_status(SALON, "paused", None, "jour")
        assert storage.covers[SALON].pause_rule == "jour"  # cached
        await storage.async_rename_rule("jour", "journee", save=False)
        assert storage.covers[SALON].pause_rule == "journee"

    @pytest.mark.asyncio
    async def test_import_keeps_the_running_pause(self, storage) -> None:
        storage.update_cover_status(SALON, "paused", None, "jour")
        data = storage.get_export_data()
        assert "pause_rule" not in data["covers"][SALON]
        data["pause_end_mode"] = "first"
        data["covers"][SALON].update(pause_rule="autre", pause_end_mode="rule")
        await storage.async_import_data(data)
        assert storage.pause_end_mode == "first"
        cover = storage.covers[SALON]
        assert (cover.status, cover.pause_rule, cover.pause_end_mode) == ("paused", "jour", "rule")

    def test_model_ignores_invalid_values(self) -> None:
        cover = CoverConfig.from_dict({
            "entity_id": SALON, "name": "S", "pause_rule": 3, "pause_end_mode": ["rule"]})
        assert cover.pause_rule is None and cover.pause_end_mode is None
