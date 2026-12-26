"""Random delay of a scenario: covers that do not all move together.

When another rule takes over a cover, the cover waits for a time drawn between
0 and the maximum of the active scenario. Drawn per cover and per takeover, so
the order and the times change every day (presence simulation).

Never delayed: safety rules, window lock, venting, wind protection, the return
to the rule after one of them or after a pause, a scenario change, a rule that
takes over because the configuration was edited, automation switched on again
and a requested resend.

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

import logging
import random
from typing import Any

from . import coordinator_common as common
from .models import CoverStatus

# Same logger as the coordinator: the split does not change the log names
_LOGGER = logging.getLogger(__package__ + ".coordinator")

# In place of the last rule seen: the next rule applies at once
_AT_ONCE = object()


class RandomDelayMixin:
    """Random delay before a new rule moves a cover."""

    # Configuration edited since the last cycle started / before this cycle
    _rules_edited: bool = False
    _edited_cycle: bool = False

    def apply_edits_at_once(self) -> None:
        """Rules edited by the user: a rule that takes over now is not delayed.

        Covers already waiting for a rule that did not change keep waiting.
        """
        self._rules_edited = True

    def _start_delay_cycle(self) -> None:
        """Start of an update cycle: take the edits made before it into account."""
        self._edited_cycle, self._rules_edited = self._rules_edited, False

    def _random_delay_seconds(self) -> int:
        """Maximum delay of the active scenario."""
        scenario = self.storage.scenarios.get(self.storage.effective_active_scenario)
        return scenario.random_delay * 60 if scenario else 0

    def _skip_random_delay(self, entity_id: str) -> None:
        """The rules do not drive the cover, or a user acted: no delay next."""
        self._runtime_dict("_delay_rule")[entity_id] = _AT_ONCE
        self._runtime_dict("_delay_until").pop(entity_id, None)

    def _in_random_delay(self, entity_id: str) -> bool:
        """Whether the cover waits before following its new rule."""
        return entity_id in self._runtime_dict("_delay_until")

    def _update_random_delay(
        self, entity_id: str, cover_data: dict[str, Any], status: CoverStatus, safety: bool
    ) -> bool:
        """Draw or follow the delay of a cover (each apply cycle); True while it waits."""
        if safety or status not in (CoverStatus.AUTO, CoverStatus.VENTING) or not self.storage.enabled:
            self._skip_random_delay(entity_id)
            return False
        rules, waits = self._runtime_dict("_delay_rule"), self._runtime_dict("_delay_until")
        rule_id = cover_data.get("matching_rule_id")
        # Unknown after a restart: a cover that was waiting gets a new delay
        # instead of all of them moving together
        known = entity_id in rules
        previous = rules.get(entity_id)
        rules[entity_id] = rule_id
        maximum = self._random_delay_seconds()
        if (
            not maximum
            or cover_data.get("target_position") is None
            or previous is _AT_ONCE
            or (self._edited_cycle and known and previous != rule_id)
            or entity_id in self._runtime_set("_resend_requested")
        ):
            waits.pop(entity_id, None)
            return False
        now = common.time_mod.monotonic()
        if not known or previous != rule_id:
            delay = random.uniform(0, maximum)
            waits[entity_id] = now + delay
            _LOGGER.debug("[%s] Random delay: rule %s applies in %d s", entity_id, rule_id, delay)
        if entity_id not in waits:
            return False
        # Maximum lowered in the meantime
        waits[entity_id] = min(waits[entity_id], now + maximum)
        if now < waits[entity_id]:
            return True
        del waits[entity_id]
        return False
