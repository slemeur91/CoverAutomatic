"""Safety rules with manual re-arm: the cover stays held until someone re-arms it.

A safety rule with manual_rearm keeps driving the covers it took over after
its conditions stopped matching (smoke detector back to off): no other rule
moves them, a manual move creates no pause. Re-arming (panel, card, service,
button entity) hands them back to AUTO; it is refused while the rule's
conditions still match. The latched covers survive a restart.

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

import logging
from typing import Any

from .const import LOG_EVENT_RULE, LOG_EVENT_STATUS
from .coordinator_common import _is_safety
from .models import CoverStatus, CoverTarget

# Same logger as the coordinator: the split does not change the log names
_LOGGER = logging.getLogger(__package__ + ".coordinator")

# Statuses a re-arm leaves alone: the protection keeps the cover
_PROTECTIVE = (CoverStatus.LOCKED, CoverStatus.VENTING, CoverStatus.WIND_PROTECTED)


class LatchMixin:
    """Safety rules with manual re-arm (latched covers)."""

    def _latched(self) -> dict[str, str]:
        """Latched covers: entity id -> id of the safety rule holding it."""
        return self._runtime_dict("_safety_latched")

    def is_safety_latched(self, entity_id: str) -> bool:
        """Whether a safety rule with manual re-arm holds the cover."""
        return entity_id in self._latched()

    def _latch_rule(self, rule_id: str | None, entity_id: str | None = None) -> Any:
        """The rule when it is (still) an enabled safety rule with manual re-arm.

        With entity_id, the rule must also still target that cover.
        """
        rule = self.storage.rules.get(rule_id) if rule_id else None
        if rule is None or not rule.enabled or not rule.safety or not getattr(rule, "manual_rearm", False):
            return None
        if entity_id is not None:
            cover = self.storage.covers.get(entity_id)
            if cover is None or not self.engine._rule_applies_to_cover(rule, cover):
                return None
        return rule

    def _outranks(self, rule_id: str, other_id: str) -> bool:
        """Whether rule_id wins over other_id (engine order: priority, then id)."""
        rule, other = self.storage.rules.get(rule_id), self.storage.rules.get(other_id)
        if rule is None or other is None:
            return False
        return (-rule.priority, rule.id) < (-other.priority, other.id)

    def _apply_safety_latch(
        self, entity_id: str, status: CoverStatus, engine_result: Any, in_grace: bool = False
    ) -> tuple[Any, bool]:
        """Latch / keep a latched cover on its safety rule.

        Returns the result to use for the cover and whether a re-arm must be
        refused now (the latching rule's conditions still match). No new
        latch during the startup grace period (sensor states not settled);
        a latch restored from the store is kept.
        """
        latched = self._latched()
        held = latched.get(entity_id)
        winner = engine_result.rule_id if _is_safety(engine_result) else None
        if not in_grace and winner and winner != held and self._latch_rule(winner) is not None and (
            held is None or self._outranks(winner, held)
        ):
            latched[entity_id] = winner
            self._log_latch(entity_id, winner)
            self._persist_runtime_state()
            return engine_result, True
        if held is None:
            return engine_result, False
        rule = self._latch_rule(held, entity_id)
        if rule is None:
            # Rule deleted, disabled, no longer a re-arm safety rule or no
            # longer targeting the cover
            latched.pop(entity_id, None)
            _LOGGER.info("[%s] Safety latch of rule %s dropped (rule changed)", entity_id, held)
            self._log(LOG_EVENT_STATUS, entity_id, f"Safety latch of {held} dropped (rule changed)",
                      {"key": "safety_latch_dropped", "rule_id": held})
            self._persist_runtime_state()
            return engine_result, False
        if winner == held:
            return engine_result, True
        if status == CoverStatus.LOCKED or (winner and self._outranks(winner, held)):
            # Open window, or a stronger safety rule: they keep the hand
            return engine_result, False
        return CoverTarget(
            position=rule.target_position,
            tilt_position=rule.target_tilt_position,
            rule_id=rule.id,
            rule_name=rule.name,
            safety=True,
        ), False

    def _log_latch(self, entity_id: str, rule_id: str) -> None:
        rule = self.storage.rules.get(rule_id)
        name = rule.name if rule else rule_id
        _LOGGER.warning("[%s] Held by safety rule '%s' until re-armed", entity_id, name)
        self._log(LOG_EVENT_RULE, entity_id, f"Held by safety rule {name} (manual re-arm)",
                  {"key": "safety_latched", "rule_id": rule_id, "rule_name": name})

    def rearm(self, entity_ids: list[str] | None = None) -> dict[str, list[str]]:
        """Re-arm latched covers (all when entity_ids is None).

        A cover whose latching rule still matches is refused. A re-armed
        cover returns to AUTO (MANUAL with its automation off; a window or
        wind protection keeps its status) and joins its rule right away.
        """
        latched = self._latched()
        targets = list(latched) if entity_ids is None else [e for e in entity_ids if e in latched]
        covers = (self.data or {}).get("covers") or {}
        done: list[str] = []
        refused: list[str] = []
        for entity_id in targets:
            rule_id = latched[entity_id]
            rule = self.storage.rules.get(rule_id)
            name = rule.name if rule else rule_id
            if (covers.get(entity_id) or {}).get("rearm_blocked"):
                refused.append(entity_id)
                self._log(LOG_EVENT_STATUS, entity_id, f"Re-arm refused: {name} still active",
                          {"key": "safety_rearm_refused", "rule_id": rule_id, "rule_name": name})
                continue
            latched.pop(entity_id)
            self._release_to_auto(entity_id)
            done.append(entity_id)
            _LOGGER.info("[%s] Re-armed (safety rule '%s')", entity_id, name)
            self._log(LOG_EVENT_STATUS, entity_id, f"Re-armed ({name})",
                      {"key": "safety_rearmed", "rule_id": rule_id, "rule_name": name})
        if done:
            self._persist_runtime_state()
            self._schedule_refresh()
        return {"rearmed": done, "refused": refused}

    def _release_to_auto(self, entity_id: str) -> None:
        """Status of a re-armed cover: back to AUTO, its rule applied at once."""
        status = self._cover_states.get(entity_id, CoverStatus.AUTO)
        if status in _PROTECTIVE:
            return
        cover_raw = self.storage.get_cover_raw(entity_id)
        target = self._status_for_automation(CoverStatus.AUTO, cover_raw)
        self._runtime_dict("_pause_manual").pop(entity_id, None)
        self._cover_states[entity_id] = target
        self.storage.update_cover_status(entity_id, target.value, None)
        if target != status:
            self._log(LOG_EVENT_STATUS, entity_id, f"{status.value} -> {target.value}",
                      {"key": "status_change", "from": status.value, "to": target.value})
        self._sync_expected_after_protective_exit(entity_id)
        if target == CoverStatus.AUTO:
            self._post_protective_exit.add(entity_id)
