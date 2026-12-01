"""How a pause ends: after its duration, at the next rule change, or whichever comes first.

Each pause keeps the way it was started with, in the stored cover data:
- pause_until: end time (None: no time limit);
- pause_rule: rule that was winning when the pause started, "" when none was
  (None: the pause does not end with a rule change).
A settings change therefore only applies to the next pause.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from . import coordinator_common as common
from . import i18n
from .const import LOG_EVENT_STATUS
from .coordinator_common import SETTLE_TIME, STARTUP_GRACE_PERIOD
from .models import PAUSE_END_DURATION, PAUSE_END_MODES, PAUSE_END_RULE, CoverConfig, CoverStatus

if TYPE_CHECKING:
    from .engine import RuleEngine
    from .storage import CoverAutomaticStorage

_LOGGER = logging.getLogger(__name__)


def pause_running(cover_raw: dict[str, Any]) -> bool:
    """Whether a stored pause still runs (restored after a restart)."""
    pause_until = cover_raw.get("pause_until")
    if pause_until:
        return common.dt_util.now().timestamp() < pause_until
    return isinstance(cover_raw.get("pause_rule"), str)


class PauseMixin:
    """End of a pause at a rule change (part of the coordinator)."""

    if TYPE_CHECKING:
        engine: RuleEngine
        storage: CoverAutomaticStorage

    def _pause_end_mode(self, cover: CoverConfig) -> str:
        """How a pause of this cover ends (its own setting, else the global one)."""
        mode = cover.pause_end_mode or self.storage.pause_end_mode
        return mode if mode in PAUSE_END_MODES else PAUSE_END_DURATION

    def _new_pause_end(self, cover: CoverConfig) -> tuple[str, int, float | None, str | None]:
        """(mode, minutes, pause_until, pause_rule) of a pause starting now."""
        mode = self._pause_end_mode(cover)
        minutes = cover.pause_duration if cover.pause_duration is not None else self.storage.pause_duration
        pause_until = None
        if mode != PAUSE_END_RULE:
            pause_until = common.dt_util.now().timestamp() + minutes * 60
        pause_rule = None if mode == PAUSE_END_DURATION else self._winning_rule_id(cover)
        return mode, minutes, pause_until, pause_rule

    def _winning_rule_id(self, cover: CoverConfig) -> str:
        """Winning rule without the safety rules ("" when none wins).

        Safety rules act during a pause and end it when they are released:
        they are no rule change of their own.
        """
        result = self.engine.evaluate_cover(cover, skip_safety=True)
        return (result.rule_id or "") if result is not None else ""

    def _end_pause_on_rule_change(self, cover: CoverConfig) -> bool:
        """End a pause once another rule wins than when it started.

        Rules are compared, not positions (two rules may ask for the same
        one); no winning rule is a change too. Like the end of the duration,
        this also runs with the global automation off. Returns True when the
        pause ended.
        """
        entity_id = cover.entity_id
        cover_raw = self.storage.get_cover_raw(entity_id)
        started_with = cover_raw.get("pause_rule") if cover_raw else None
        if not isinstance(started_with, str) or self._cover_states.get(entity_id) != CoverStatus.PAUSED:
            return False
        winner = self._winning_rule_id(cover)
        if (
            winner == started_with
            or self._cover_moving(entity_id)
            or not self._durations_settled(cover)
        ):
            return False
        rule = self.storage.rules.get(winner) if winner else None
        rule_name = rule.name if rule else (winner or "-")
        _LOGGER.info("[%s] Pause ended: rule change %s -> %s",
                     entity_id, started_with or "-", winner or "-")
        self._runtime_dict("_pause_manual").pop(entity_id, None)
        (self._paused_at or {}).pop(entity_id, None)
        if self._is_sensor_open(cover_raw, "vent_sensor"):
            # Like an expired pause: back to the vent position (logs the change)
            self._enter_venting(entity_id, cover_raw, "rule change, vent open")
            return True
        self._log(LOG_EVENT_STATUS, entity_id, "paused -> auto",
                  {"key": "status_change", "from": "paused", "to": "auto"})
        self._cover_states[entity_id] = CoverStatus.AUTO
        self.storage.update_cover_status(entity_id, CoverStatus.AUTO.value, None)
        # Sync expected position to prevent false override after resume
        self._update_last_position_from_state(entity_id)
        self._logbook(i18n.text(self.hass, "resumed_rule_change", rule=rule_name), entity_id)
        return True

    def _cover_moving(self, entity_id: str) -> bool:
        """Whether the cover moves, or changed position less than SETTLE_TIME ago.

        Ending the pause then would record a position on the way as the
        expected one: the end of the move would look like a new manual move
        and start a pause with the new rule, which would be missed.
        """
        state = self.hass.states.get(entity_id)
        if state is not None and state.state in ("opening", "closing"):
            return True
        changed_at = self._runtime_dict("_position_changed_at").get(entity_id)
        return changed_at is not None and common.time_mod.monotonic() - changed_at < SETTLE_TIME

    def _durations_settled(self, cover: CoverConfig) -> bool:
        """Whether the condition durations had time to complete since startup.

        They restart from zero with Home Assistant: until then, a rule that
        was winning before the restart may look unmet.
        """
        elapsed = common.time_mod.monotonic() - self._startup_time
        interval = self.update_interval.total_seconds() if self.update_interval else 0
        return elapsed >= STARTUP_GRACE_PERIOD + self.engine.longest_duration(cover) + interval
