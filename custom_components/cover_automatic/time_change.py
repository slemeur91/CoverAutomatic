"""Evaluate the rules again right when a time condition may change.

The rules are evaluated every scan (10 s) and when a tracked entity
changes. A condition that only depends on the clock ("from 06:00",
"after sunset +30", the end of a stability duration) would otherwise take
effect up to a scan late. After every cycle, a single callback is set at
the next such moment (RuleEngine.next_time_change). It only asks for a
refresh: the cycle it triggers keeps every protection (startup grace,
minimum time between changes, wind, contacts, pauses).
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers.event import async_track_point_in_utc_time

from . import coordinator_common as common

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .engine import RuleEngine

_LOGGER = logging.getLogger(__name__)

# Just past the moment: the conditions compare with ">=" / "<" / "<="
TIME_CHANGE_MARGIN = 0.2  # seconds


class TimeChangeMixin:
    """Coordinator part: refresh at the next time condition change."""

    if TYPE_CHECKING:
        hass: HomeAssistant
        engine: RuleEngine
        _ha_stopping: bool

        def _request_refresh(self) -> None: ...

    # Cancels the pending callback (a single one at a time)
    _unsub_time_change: Any = None

    def _schedule_time_change(self) -> None:
        """Set the callback at the next time condition change (replaces the previous one)."""
        self._cancel_time_change()
        try:
            moment = self.engine.next_time_change(common.dt_util.utcnow().timestamp())
            if moment is None:
                return
            when = common.dt_util.utc_from_timestamp(moment + TIME_CHANGE_MARGIN)
            self._unsub_time_change = async_track_point_in_utc_time(
                self.hass, self._async_on_time_change, when
            )
        except Exception:  # noqa: BLE001 -- never block the cycle: the periodic scan still runs
            _LOGGER.exception("Failed to schedule the next time condition change")

    @callback
    def _async_on_time_change(self, _now: Any) -> None:
        self._unsub_time_change = None
        if not self._ha_stopping:
            self._request_refresh()

    def _cancel_time_change(self) -> None:
        if self._unsub_time_change:
            self._unsub_time_change()
            self._unsub_time_change = None
