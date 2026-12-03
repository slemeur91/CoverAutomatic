"""State values of native HA conditions checked against the entity's states.

Two jobs, both on the ``state`` conditions stored in ``ha_condition``
rule conditions (nested ``and`` / ``or`` / ``not`` included):

- unknown_states(): values that the tested entity cannot take, for an
  entity that publishes its possible states (``options`` attribute: enum
  sensors, input_select, select). Shown in the panel and as a Home
  Assistant repair issue, so a rule that silently never matches is seen
  (e.g. an input_select option renamed, an integration that translated its
  states).
- migrate_meteo_france(): one-shot conversion of the Météo-France alert
  sensor states. Home Assistant 2026.12 changed them from French
  (Vert/Jaune/Orange/Rouge) to green/yellow/orange/red; the per-risk
  attributes stayed French and are not touched.
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from . import ha_condition as hac
from .const import DOMAIN, LOG_EVENT_RULE
from .models import ConditionType

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .storage import CoverAutomaticStorage

_LOGGER = logging.getLogger(__name__)

ISSUE_PREFIX = "unknown_state_"
ISSUE_TRANSLATION_KEY = "unknown_state"

# Every entity can take these, whatever its options
ALWAYS_POSSIBLE = frozenset({"unavailable", "unknown"})

MIGRATION_METEO_FRANCE_ALERT = "meteo_france_alert_en"
METEO_FRANCE_PLATFORM = "meteo_france"
METEO_FRANCE_ALERT_STATES = {
    "Vert": "green", "Jaune": "yellow", "Orange": "orange", "Rouge": "red",
}
_ALERT_OPTIONS = frozenset(METEO_FRANCE_ALERT_STATES.values())


def iter_state_conditions(config: Any) -> Iterator[dict[str, Any]]:
    """Yield every ``state`` condition dict of a config (nested ones included)."""
    if isinstance(config, list):
        for item in config:
            yield from iter_state_conditions(item)
        return
    if not isinstance(config, dict):
        return
    if config.get("condition") == "state":
        yield config
    elif config.get("condition") in ("and", "or", "not"):
        yield from iter_state_conditions(config.get("conditions"))


def _entity_ids(cond: dict[str, Any]) -> list[str]:
    entity_id = cond.get("entity_id")
    if isinstance(entity_id, str):
        return [entity_id]
    if isinstance(entity_id, list):
        return [e for e in entity_id if isinstance(e, str)]
    return []


def _values(cond: dict[str, Any]) -> list[str]:
    state = cond.get("state")
    if state is None:
        return []
    items = state if isinstance(state, list) else [state]
    return [str(v) for v in items if v is not None]


def _options(hass: HomeAssistant, entity_id: str) -> list[str] | None:
    """Possible states published by the entity, None when it publishes none."""
    state = hass.states.get(entity_id)
    if state is None:
        return None
    options = state.attributes.get("options")
    if not isinstance(options, list) or not options:
        return None
    return [str(o) for o in options]


def unknown_states(hass: HomeAssistant, config: Any) -> list[dict[str, str]]:
    """State values the tested entity cannot take: [{entity_id, value}].

    Only for the entity state (an attribute has no list of possible values)
    and only for entities that publish their possible states; an entity
    that is missing or unavailable is not judged (no false alarm at
    startup).
    """
    found: list[dict[str, str]] = []
    for cond in iter_state_conditions(config):
        if cond.get("attribute"):
            continue
        values = _values(cond)
        for entity_id in _entity_ids(cond):
            options = _options(hass, entity_id)
            if options is None:
                continue
            for value in values:
                if value in ALWAYS_POSSIBLE or value in options:
                    continue
                item = {"entity_id": entity_id, "value": value}
                if item not in found:
                    found.append(item)
    return found


def _is_meteo_france(registry: er.EntityRegistry, entity_id: str) -> bool:
    entry = registry.async_get(entity_id)
    return entry is not None and entry.platform == METEO_FRANCE_PLATFORM


def _english_alert(hass: HomeAssistant, entity_id: str) -> bool | None:
    """True: the alert sensor publishes the English states; None: not known yet."""
    options = _options(hass, entity_id)
    if options is None:
        return None
    return _ALERT_OPTIONS.issubset(options)


def migrate_meteo_france(
    hass: HomeAssistant, rules: dict[str, Any],
) -> tuple[bool, list[dict[str, Any]]]:
    """Convert the French alert states of Météo-France sensors (in place).

    rules is the raw stored rules dict. Returns (done, changes): done is
    False while a condition to convert waits for its sensor (not loaded
    yet, or a Home Assistant that still uses the French states), so the
    migration is tried again later. changes lists what was converted:
    {rule_id, rule_name, entity_id, from, to}.
    """
    registry: er.EntityRegistry | None = None
    done = True
    changes: list[dict[str, Any]] = []
    for rule_id, rule_data in rules.items() if isinstance(rules, dict) else ():
        if not isinstance(rule_data, dict):
            continue
        for cond in rule_data.get("conditions") or ():
            if not isinstance(cond, dict) or cond.get("type") != "ha_condition":
                continue
            params = cond.get("params")
            if not isinstance(params, dict):
                continue
            converted = False
            for state_cond in iter_state_conditions(params.get("config")):
                if state_cond.get("attribute"):
                    continue
                french = [v for v in _values(state_cond) if v in METEO_FRANCE_ALERT_STATES]
                if not french:
                    continue
                if registry is None:
                    registry = er.async_get(hass)
                entities = _entity_ids(state_cond)
                # Converted only when every tested entity is a Météo-France
                # sensor: another entity may really use these French values
                # (the unknown state warning shows the mixed case).
                if not entities or not all(_is_meteo_france(registry, e) for e in entities):
                    continue
                ready = [_english_alert(hass, e) for e in entities]
                if not all(ready):
                    done = False
                    continue
                state = state_cond["state"]
                if isinstance(state, list):
                    state_cond["state"] = [
                        METEO_FRANCE_ALERT_STATES.get(str(v), v) for v in state
                    ]
                else:
                    state_cond["state"] = METEO_FRANCE_ALERT_STATES[str(state)]
                converted = True
                changes.extend(
                    {
                        "rule_id": rule_id,
                        "rule_name": rule_data.get("name") or rule_id,
                        "entity_id": ", ".join(entities),
                        "from": value,
                        "to": METEO_FRANCE_ALERT_STATES[value],
                    }
                    for value in french
                )
            if converted and params.get("yaml"):
                # The YAML text shown by the editor follows the config
                params["yaml"] = hac.dump_yaml(params.get("config"))
    return done, changes


def rule_unknown_states(hass: HomeAssistant, rule: Any) -> list[dict[str, str]]:
    """unknown_states() of every native HA condition of a rule."""
    found: list[dict[str, str]] = []
    for cond in rule.conditions:
        if cond.type != ConditionType.HA_CONDITION:
            continue
        for item in unknown_states(hass, cond.params.get("config")):
            if item not in found:
                found.append(item)
    return found


class StateCheckMixin:
    """Coordinator part: Météo-France migration and unknown state issues."""

    if TYPE_CHECKING:
        hass: HomeAssistant
        storage: CoverAutomaticStorage

        def _log(
            self, event_type: str, entity_id: str | None = None,
            message: str = "", data: dict[str, Any] | None = None,
        ) -> None: ...

        def _in_startup_grace(self) -> bool: ...

    # Repair issues raised by this coordinator: issue id -> placeholders
    _state_issues: dict[str, dict[str, str]] | None = None

    def _check_condition_states(self) -> None:
        """Run the pending Météo-France migration, then refresh the repair issues.

        Called at every update cycle (cheap: a walk over the stored rules).
        """
        self._run_meteo_france_migration()
        self._update_state_issues()

    def _run_meteo_france_migration(self) -> None:
        storage = self.storage
        data = storage._data
        done = data.get("migrations")
        if not isinstance(done, list):
            done = data["migrations"] = []
        if MIGRATION_METEO_FRANCE_ALERT in done:
            return
        finished, changes = migrate_meteo_france(self.hass, data.get("rules"))
        for change in changes:
            _LOGGER.info(
                "Rule '%s': Météo-France alert state of %s converted (%s -> %s)",
                change["rule_name"], change["entity_id"], change["from"], change["to"],
            )
            self._log(
                LOG_EVENT_RULE, None,
                f"{change['rule_name']}: {change['entity_id']} {change['from']} -> {change['to']}",
                {"key": "condition_converted", "rule_id": change["rule_id"],
                 "rule_name": change["rule_name"], "sensor": change["entity_id"],
                 "from": change["from"], "to": change["to"]},
            )
        if changes:
            storage._invalidate_cache()
        if finished:
            done.append(MIGRATION_METEO_FRANCE_ALERT)
        if changes or finished:
            storage._schedule_save()

    def _update_state_issues(self) -> None:
        """One repair issue per enabled rule testing a state its entity cannot take.

        Not during the startup grace period: entities still loading may show
        provisional states, which would raise issues that vanish right away.
        """
        if self._in_startup_grace():
            return
        storage = self.storage
        wanted: dict[str, dict[str, str]] = {}
        if storage.warn_unknown_states:
            for rule_id, rule in storage.rules.items():
                if not rule.enabled:
                    continue
                items = rule_unknown_states(self.hass, rule)
                if items:
                    wanted[ISSUE_PREFIX + rule_id] = {
                        "rule": rule.name,
                        "states": ", ".join(f"{i['entity_id']} = {i['value']}" for i in items),
                    }
        previous = self._state_issues or {}
        for issue_id in previous.keys() - wanted.keys():
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        for issue_id, placeholders in wanted.items():
            if previous.get(issue_id) != placeholders:
                ir.async_create_issue(
                    self.hass, DOMAIN, issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=ISSUE_TRANSLATION_KEY,
                    translation_placeholders=placeholders,
                )
        self._state_issues = wanted

    def _clear_state_issues(self) -> None:
        """Remove the repair issues of this coordinator (unload)."""
        for issue_id in self._state_issues or {}:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        self._state_issues = {}
