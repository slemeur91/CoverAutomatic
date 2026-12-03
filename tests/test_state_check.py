"""Tests for state_check: unknown condition states and the Météo-France migration.

A real (minimal) HomeAssistant instance is used for the states; the entity
registry (platform of the alert sensor) and the issue registry (repairs)
are replaced by small fakes.
"""
from __future__ import annotations

import copy
from typing import Any
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from homeassistant import loader
from homeassistant.core import HomeAssistant

from custom_components.cover_automatic import state_check as sc
from custom_components.cover_automatic.const import DOMAIN
from custom_components.cover_automatic.storage import CoverAutomaticStorage

ALERT = "sensor.91_weather_alert"
ALERT_ATTRS = {
    "options": ["green", "yellow", "orange", "red"],
    "device_class": "enum",
    "Vent violent": "Vert",
}


class _Issue:
    def __init__(self, translation_key: str, translation_placeholders: dict[str, str]) -> None:
        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders


@pytest_asyncio.fixture
async def hass(tmp_path, monkeypatch):
    """HomeAssistant with a Météo-France alert sensor and an input_select."""
    instance = HomeAssistant(str(tmp_path))
    loader.async_setup(instance)
    platforms = {ALERT: "meteo_france", "input_select.alerte": "input_select"}
    registry = MagicMock()
    registry.async_get.side_effect = lambda eid: (
        MagicMock(platform=platforms[eid]) if eid in platforms else None
    )
    monkeypatch.setattr(sc.er, "async_get", lambda _hass: registry)
    issues: dict[tuple[str, str], _Issue] = {}
    instance.data["test_issues"] = issues

    def create(_hass, domain, issue_id, *, translation_key, translation_placeholders, **_kw):
        issues[(domain, issue_id)] = _Issue(translation_key, translation_placeholders)

    monkeypatch.setattr(sc.ir, "async_create_issue", create)
    monkeypatch.setattr(sc.ir, "async_delete_issue", lambda _h, d, i: issues.pop((d, i), None))
    instance.states.async_set(ALERT, "green", ALERT_ATTRS)
    instance.states.async_set(
        "input_select.calendrier", "Travail", {"options": ["Travail", "TéléTravail", "Absent"]},
    )
    instance.states.async_set("sensor.condition", "Brouillard dense")
    yield instance
    await instance.async_stop(force=True)


def _state(entity_id: str, state: Any, **extra: Any) -> dict[str, Any]:
    return {"condition": "state", "entity_id": entity_id, "state": state, **extra}


def _rules(*configs: dict[str, Any], yaml: str = "") -> dict[str, Any]:
    return {
        "alerte_meteo": {
            "id": "alerte_meteo", "name": "Alerte Météo", "enabled": True,
            "conditions": [
                {"type": "ha_condition", "params": {"ui": "form", "config": c, "yaml": yaml}}
                for c in configs
            ],
        },
    }


def _config(rules: dict[str, Any], idx: int = 0) -> dict[str, Any]:
    return rules["alerte_meteo"]["conditions"][idx]["params"]["config"]


# ---------------------------------------------------------------------------
# unknown_states
# ---------------------------------------------------------------------------

class TestUnknownStates:
    @pytest.mark.asyncio
    async def test_value_absent_from_options(self, hass) -> None:
        assert sc.unknown_states(hass, _state(ALERT, "Rouge")) == [
            {"entity_id": ALERT, "value": "Rouge"},
        ]

    @pytest.mark.asyncio
    async def test_possible_values_are_fine(self, hass) -> None:
        assert sc.unknown_states(hass, _state(ALERT, ["red", "orange"])) == []
        assert sc.unknown_states(hass, _state("input_select.calendrier", "TéléTravail")) == []

    @pytest.mark.asyncio
    async def test_unavailable_and_unknown_always_possible(self, hass) -> None:
        assert sc.unknown_states(hass, _state(ALERT, ["unavailable", "unknown"])) == []

    @pytest.mark.asyncio
    async def test_entity_without_options_not_judged(self, hass) -> None:
        assert sc.unknown_states(hass, _state("sensor.condition", "Orage avec grêle")) == []

    @pytest.mark.asyncio
    async def test_missing_entity_not_judged(self, hass) -> None:
        assert sc.unknown_states(hass, _state("input_select.absent", "x")) == []

    @pytest.mark.asyncio
    async def test_attribute_not_judged(self, hass) -> None:
        assert sc.unknown_states(hass, _state(ALERT, "Rouge", attribute="Vent violent")) == []

    @pytest.mark.asyncio
    async def test_nested_and_list_values(self, hass) -> None:
        config = {"condition": "or", "conditions": [
            {"condition": "not", "conditions": [_state("input_select.calendrier", ["Travail", "Teletravail"])]},
            _state(ALERT, "red"),
        ]}
        assert sc.unknown_states(hass, config) == [
            {"entity_id": "input_select.calendrier", "value": "Teletravail"},
        ]

    @pytest.mark.asyncio
    async def test_invalid_config_is_ignored(self, hass) -> None:
        assert sc.unknown_states(hass, None) == []
        assert sc.unknown_states(hass, {"condition": "template", "value_template": "{{ 1 }}"}) == []


# ---------------------------------------------------------------------------
# migrate_meteo_france
# ---------------------------------------------------------------------------

class TestMeteoFranceMigration:
    @pytest.mark.asyncio
    async def test_state_converted_attribute_kept(self, hass) -> None:
        rules = _rules(
            _state(ALERT, "Rouge", attribute="Vent violent"),
            _state("sensor.condition", ["Orage avec grêle"]),
            _state(ALERT, "Rouge"),
        )
        done, changes = sc.migrate_meteo_france(hass, rules)
        assert done is True
        assert _config(rules, 0)["state"] == "Rouge"
        assert _config(rules, 1)["state"] == ["Orage avec grêle"]
        assert _config(rules, 2)["state"] == "red"
        assert changes == [{
            "rule_id": "alerte_meteo", "rule_name": "Alerte Météo",
            "entity_id": ALERT, "from": "Rouge", "to": "red",
        }]

    @pytest.mark.asyncio
    async def test_list_and_nested(self, hass) -> None:
        rules = _rules({"condition": "not", "conditions": [_state(ALERT, ["Vert", "Jaune", "red"])]})
        done, changes = sc.migrate_meteo_france(hass, rules)
        assert done is True
        assert _config(rules)["conditions"][0]["state"] == ["green", "yellow", "red"]
        assert [c["to"] for c in changes] == ["green", "yellow"]

    @pytest.mark.asyncio
    async def test_yaml_text_follows_config(self, hass) -> None:
        rules = _rules(_state(ALERT, "Rouge"), yaml="condition: state\nentity_id: x\nstate: Rouge\n")
        sc.migrate_meteo_france(hass, rules)
        assert "state: red" in rules["alerte_meteo"]["conditions"][0]["params"]["yaml"]

    @pytest.mark.asyncio
    async def test_other_platform_not_touched(self, hass) -> None:
        hass.states.async_set("input_select.alerte", "Rouge", {"options": ["Vert", "Rouge"]})
        rules = _rules(_state("input_select.alerte", "Rouge"))
        done, changes = sc.migrate_meteo_france(hass, rules)
        assert (done, changes) == (True, [])
        assert _config(rules)["state"] == "Rouge"

    @pytest.mark.asyncio
    async def test_mixed_entities_not_touched(self, hass) -> None:
        hass.states.async_set("input_select.alerte", "Rouge", {"options": ["Vert", "Rouge"]})
        rules = _rules(_state([ALERT, "input_select.alerte"], "Rouge"))
        assert sc.migrate_meteo_france(hass, rules) == (True, [])
        assert _config(rules)["state"] == "Rouge"
        assert sc.unknown_states(hass, _config(rules)) == [{"entity_id": ALERT, "value": "Rouge"}]

    @pytest.mark.asyncio
    async def test_waits_for_sensor_not_loaded(self, hass) -> None:
        hass.states.async_remove(ALERT)
        rules = _rules(_state(ALERT, "Rouge"))
        done, changes = sc.migrate_meteo_france(hass, rules)
        assert (done, changes) == (False, [])
        assert _config(rules)["state"] == "Rouge"

    @pytest.mark.asyncio
    async def test_waits_while_sensor_still_french(self, hass) -> None:
        # Home Assistant before 2026.12: nothing to convert yet
        hass.states.async_set(ALERT, "Vert", {"options": ["Vert", "Jaune", "Orange", "Rouge"]})
        rules = _rules(_state(ALERT, "Rouge"))
        done, _ = sc.migrate_meteo_france(hass, rules)
        assert done is False
        assert _config(rules)["state"] == "Rouge"

    @pytest.mark.asyncio
    async def test_nothing_to_convert_is_done(self, hass) -> None:
        assert sc.migrate_meteo_france(hass, _rules(_state(ALERT, "red"))) == (True, [])
        assert sc.migrate_meteo_france(hass, {}) == (True, [])


# ---------------------------------------------------------------------------
# Coordinator part: migration marker, activity log, repair issues
# ---------------------------------------------------------------------------

class _Coordinator(sc.StateCheckMixin):
    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        self.hass = hass
        self.storage = CoverAutomaticStorage(hass)
        self.storage._data = data
        self.storage._schedule_save = MagicMock()
        self.log = MagicMock()
        self.in_grace = False

    def _in_startup_grace(self) -> bool:
        return self.in_grace

    def _log(self, *args: Any, **kwargs: Any) -> None:
        self.log(*args, **kwargs)


def _issue(hass: HomeAssistant, rule_id: str = "alerte_meteo") -> Any:
    return hass.data["test_issues"].get((DOMAIN, sc.ISSUE_PREFIX + rule_id))


class TestCoordinatorCheck:
    @pytest.mark.asyncio
    async def test_migration_runs_once_and_logs(self, hass) -> None:
        coord = _Coordinator(hass, {"rules": _rules(_state(ALERT, "Rouge")), "migrations": []})
        coord._check_condition_states()
        assert coord.storage._data["migrations"] == [sc.MIGRATION_METEO_FRANCE_ALERT]
        assert coord.storage.rules["alerte_meteo"].conditions[0].params["config"]["state"] == "red"
        coord.storage._schedule_save.assert_called()
        data = coord.log.call_args.args[3]
        assert data["key"] == "condition_converted"
        assert (data["from"], data["to"], data["sensor"]) == ("Rouge", "red", ALERT)
        # Done: a value set back by hand is left alone (the warning shows it)
        coord.storage._data["rules"]["alerte_meteo"]["conditions"][0]["params"]["config"]["state"] = "Rouge"
        coord.storage._invalidate_cache()
        coord._check_condition_states()
        assert _config(coord.storage._data["rules"])["state"] == "Rouge"
        assert _issue(hass) is not None

    @pytest.mark.asyncio
    async def test_migration_pending_until_sensor_loads(self, hass) -> None:
        hass.states.async_remove(ALERT)
        coord = _Coordinator(hass, {"rules": _rules(_state(ALERT, "Rouge"))})
        coord._check_condition_states()
        assert coord.storage._data["migrations"] == []
        hass.states.async_set(ALERT, "green", ALERT_ATTRS)
        coord._check_condition_states()
        assert coord.storage._data["migrations"] == [sc.MIGRATION_METEO_FRANCE_ALERT]
        assert _config(coord.storage._data["rules"])["state"] == "red"

    @pytest.mark.asyncio
    async def test_repair_issue_created_and_removed(self, hass) -> None:
        rules = _rules(_state("input_select.calendrier", "Teletravail"))
        coord = _Coordinator(hass, {"rules": rules, "migrations": [sc.MIGRATION_METEO_FRANCE_ALERT]})
        coord._check_condition_states()
        issue = _issue(hass)
        assert issue is not None
        assert issue.translation_key == sc.ISSUE_TRANSLATION_KEY
        assert issue.translation_placeholders == {
            "rule": "Alerte Météo", "states": "input_select.calendrier = Teletravail",
        }
        # Fixed: the issue goes away
        _config(rules)["state"] = "TéléTravail"
        coord.storage._invalidate_cache()
        coord._check_condition_states()
        assert _issue(hass) is None

    @pytest.mark.asyncio
    async def test_no_issue_during_startup_grace(self, hass) -> None:
        hass.states.async_remove(ALERT)
        coord = _Coordinator(hass, {
            "rules": _rules(
                _state("input_select.calendrier", "Teletravail"), _state(ALERT, "Rouge"),
            ),
            "migrations": [],
        })
        coord.in_grace = True
        coord._check_condition_states()
        assert _issue(hass) is None
        # The Météo-France migration is not delayed: it keeps retrying
        hass.states.async_set(ALERT, "green", ALERT_ATTRS)
        coord._check_condition_states()
        assert coord.storage._data["migrations"] == [sc.MIGRATION_METEO_FRANCE_ALERT]
        assert _issue(hass) is None
        coord.in_grace = False
        coord._check_condition_states()
        assert _issue(hass) is not None

    @pytest.mark.asyncio
    async def test_setting_off_or_rule_disabled_removes_issue(self, hass) -> None:
        rules = _rules(_state("input_select.calendrier", "Teletravail"))
        coord = _Coordinator(hass, {"rules": rules, "migrations": [sc.MIGRATION_METEO_FRANCE_ALERT]})
        coord._check_condition_states()
        assert _issue(hass) is not None
        coord.storage._data["warn_unknown_states"] = False
        coord._check_condition_states()
        assert _issue(hass) is None
        coord.storage._data["warn_unknown_states"] = True
        rules["alerte_meteo"]["enabled"] = False
        coord.storage._invalidate_cache()
        coord._check_condition_states()
        assert _issue(hass) is None

    @pytest.mark.asyncio
    async def test_clear_on_unload(self, hass) -> None:
        coord = _Coordinator(hass, {
            "rules": _rules(_state("input_select.calendrier", "Teletravail")),
            "migrations": [sc.MIGRATION_METEO_FRANCE_ALERT],
        })
        coord._check_condition_states()
        coord._clear_state_issues()
        assert _issue(hass) is None

    @pytest.mark.asyncio
    async def test_setting_default_on(self, hass) -> None:
        storage = CoverAutomaticStorage(hass)
        storage._data = {}
        assert storage.warn_unknown_states is True
        storage.warn_unknown_states = False
        assert copy.deepcopy(storage._data) == {"warn_unknown_states": False}
