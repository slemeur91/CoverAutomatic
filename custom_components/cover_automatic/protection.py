"""Commands of the protections (window lock, venting, wind) and their resend.

A protection sends its position once, when it starts. A cover that does not
react at all (lost radio or cloud command) would stay closed in front of an
open window, or down in a storm: the command is sent again, as for the rules.

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

import logging
from typing import Any

from . import coordinator_common as common
from .const import LOG_EVENT_STATUS, TILT_COMMAND_DELAY
from .coordinator_common import _UNUSABLE_STATES, MANUAL_OVERRIDE_TOLERANCE
from .models import CoverStatus

# Same logger as the coordinator: the split does not change the log names
_LOGGER = logging.getLogger(__package__ + ".coordinator")


def _near(a: int | None, b: int | None) -> bool:
    return a is not None and b is not None and abs(a - b) <= MANUAL_OVERRIDE_TOLERANCE


class ProtectionMixin:
    """Commands of the protections, sent again when they are lost."""

    def _protections(self) -> dict[str, dict[str, Any]]:
        """Protection commands not confirmed yet, per cover.

        "target": raw position; "before": raw position our previous command
        was still taking the cover to; "tilt": raw tilt sent with the command.
        The start is in _move_start, as for the rules (missing when the cover
        was unavailable).
        """
        return self._runtime_dict("_protection_commands")

    def _expect_protective_move(self, entity_id: str, raw_position: int) -> None:
        """Register a move commanded by a protection (lock, vent, wind).

        Its end must not be read as a manual move, also when the protection
        ends while the cover is still travelling (pending settle, see
        _sync_expected_position).
        """
        known = self._protections().get(entity_id)
        if known is None or self._last_positions.get(entity_id) != raw_position:
            before = self._position_under_way(entity_id)
            known = {"target": raw_position, "before": None if before == raw_position else before, "tilt": None}
        now = common.time_mod.monotonic()
        self._last_positions[entity_id] = raw_position
        self._last_command_time[entity_id] = now
        self._pending_settle.add(entity_id)
        # Followed like a command of the rules, to notice when it is lost
        self._forget_protection(entity_id)
        self._runtime_dict("_protection_given_up").pop(entity_id, None)
        self._protections()[entity_id] = known
        self._runtime_set("_moved_since_command").discard(entity_id)
        if self._lost_command_retries:
            self._lost_command_retries.pop(entity_id, None)
        state = self.hass.states.get(entity_id)
        start = self._raw_position(state) if state is not None and state.state not in _UNUSABLE_STATES else None
        if start is None:
            self._move_start.pop(entity_id, None)
        else:
            self._move_start[entity_id] = (now, start, raw_position)

    def _protection_tilt(self, entity_id: str, raw_tilt: int) -> None:
        """Send the tilt of a protection after its move."""
        self._last_tilt_positions[entity_id] = raw_tilt
        self._tilt_orders().pop(entity_id, None)
        self._schedule_tilt(entity_id, raw_tilt, TILT_COMMAND_DELAY)
        if (command := self._protections().get(entity_id)) is not None:
            command["tilt"] = raw_tilt

    def _forget_protection(self, entity_id: str) -> None:
        """The command of the protection is confirmed or no longer matters."""
        if self._protections().pop(entity_id, None) is not None:
            self._move_start.pop(entity_id, None)

    def _check_protection(self, entity_id: str, status: CoverStatus) -> bool:
        """Follow the last protection command of a cover (each apply cycle).

        Returns True when there is nothing else to do this cycle: lost and
        handled, or given up (the cover does not react any more).
        """
        if self._still_given_up(entity_id, status):
            return True
        if entity_id not in self._protections() or self._reload_held(entity_id):
            return False
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (*_UNUSABLE_STATES, "opening", "closing"):
            return False
        if (
            common.time_mod.monotonic() - self._last_command_time.get(entity_id, 0) < self._settle_time(entity_id)
            # Wind commands still waiting for their turn: not sent yet
            or (status == CoverStatus.WIND_PROTECTED and any(not t.done() for t in self._wind_task_set()))
        ):
            return False
        current = self._raw_position(state)
        return current is not None and self._handle_lost_protection(entity_id, current)

    def _handle_lost_protection(self, entity_id: str, current: int) -> bool:
        """Settle time over: send the command again if it was lost.

        Returns False when it was not lost (cover arrived, or moved by hand:
        a counter-order is never overridden).
        """
        if not self._protection_lost(entity_id, current):
            self._forget_protection(entity_id)
            return False
        command = self._protections()[entity_id]
        target = command["target"]
        if not self._protection_wanted(entity_id, target, current):
            # The protection ended meanwhile: neither sent again nor taken for
            # a manual move, the cover follows its rule from where it is
            _LOGGER.debug("[%s] Lost command %d%% no longer needed", entity_id, target)
            self._forget_protection(entity_id)
            self._pending_settle.discard(entity_id)
            self._last_positions[entity_id] = current
            return True
        cover_raw = self.storage.get_cover_raw(entity_id) or {}
        if not self._resend_command(entity_id, cover_raw, current, current, target):
            self._log_protection(entity_id, "protection_failed", current, target)
            self._forget_protection(entity_id)
            self._pending_settle.discard(entity_id)
            self._last_positions[entity_id] = current
            self._runtime_dict("_protection_given_up")[entity_id] = (target, current)
            return True
        command["before"] = None
        self._runtime_set("_moved_since_command").discard(entity_id)
        if not self._reload_held(entity_id):  # else sent after the reload
            self._log_protection(entity_id, "protection_resent", current, target)
            if command["tilt"] is not None:
                self._protection_tilt(entity_id, command["tilt"])
        return True

    def _protection_lost(self, entity_id: str, current: int) -> bool:
        """Whether the last protection command had no effect (raw position)."""
        command = self._protections().get(entity_id)
        if command is None or self._last_positions.get(entity_id) != command["target"]:
            return False
        if _near(current, command["target"]):
            return False
        # Not moved at all (start unknown: the cover was unavailable), or gone
        # where our previous command sent it
        move = self._move_start.get(entity_id)
        moved = entity_id in self._runtime_set("_moved_since_command")
        return (not moved and (move is None or _near(current, move[1]))) or _near(current, command["before"])

    def _still_given_up(self, entity_id: str, status: CoverStatus) -> bool:
        """Whether the vent command just given up is all the rules would send.

        A tilted window leaves the cover to the rules, never below the vent
        position: they would try the same command again, then take the cover
        for moved by hand. Until the window, the target or the cover changes.
        """
        given_up = self._runtime_dict("_protection_given_up")
        if entity_id not in given_up:
            return False
        target, position = given_up[entity_id]
        state = self.hass.states.get(entity_id)
        cover_raw = self.storage.get_cover_raw(entity_id)
        if (
            status == CoverStatus.VENTING
            and cover_raw is not None
            and entity_id not in self._runtime_set("_resend_requested")
            and self._data_raw_target(entity_id, cover_raw, status) in (None, target)
            and (state is None or state.state in _UNUSABLE_STATES or _near(self._raw_position(state), position))
        ):
            return True
        del given_up[entity_id]
        return False

    def _resync_expected_positions(self) -> None:
        """Expected position of every cover: the one it reports (startup).

        Except after a protection command without effect so far: it is sent
        again once the startup grace period is over.
        """
        for entity_id in self.storage._data.get("covers", {}):
            if entity_id in self._protections():
                state = self.hass.states.get(entity_id)
                current = None if state is None or state.state in _UNUSABLE_STATES else self._raw_position(state)
                if current is None or self._protection_lost(entity_id, current):
                    continue
            self._update_last_position_from_state(entity_id)

    def _protection_wanted(self, entity_id: str, target: int, current: int | None = None) -> bool:
        """Whether a protection still asks for this raw position.

        current: raw position of the cover; an open or tilted window never
        lowers it.
        """
        cover_raw = self.storage.get_cover_raw(entity_id)
        if cover_raw is None:
            return False
        status = self._cover_states.get(entity_id, CoverStatus.AUTO)
        if status != CoverStatus.WIND_PROTECTED and current is not None and (
            current <= target if cover_raw.get("inverted", False) else current >= target
        ):
            return False
        if status == CoverStatus.LOCKED:
            return not cover_raw.get("lock_hold_position") and target == self._to_raw(
                entity_id, cover_raw, self._cover_val(cover_raw, "lock_position"))
        if entity_id in self._safety_holds:
            return False
        if status == CoverStatus.WIND_PROTECTED:
            return target == self._to_raw(entity_id, cover_raw, self._wind_position())
        if not self._is_sensor_open(cover_raw, "vent_sensor") or target != self._to_raw(
            entity_id, cover_raw, self._cover_val(cover_raw, "vent_position")
        ):
            return False
        # A rule may ask for more than the vent position meanwhile
        return status != CoverStatus.VENTING or self._data_raw_target(entity_id, cover_raw, status) in (None, target)

    def _resend_after_reload(self, entity_id: str, command: dict[str, Any] | None) -> None:
        """Integration reloaded because of a lost protection command: send it now.

        The apply cycle only does it for the covers driven by the rules.
        """
        state = self.hass.states.get(entity_id)
        current = self._raw_position(state) if state is not None else None
        if command is None or not self._protection_wanted(entity_id, command["target"], current):
            return
        target = command["target"]
        self._expect_protective_move(entity_id, target)
        self.hass.async_create_task(self._position_call(entity_id, target))
        if command["tilt"] is not None:
            self._protection_tilt(entity_id, command["tilt"])

    def _log_protection(self, entity_id: str, key: str, current: int, target: int) -> None:
        """Activity log: command of a protection sent again, or given up."""
        self._log(LOG_EVENT_STATUS, entity_id, f"No reaction (still at {current}%), {target}%: {key}",
                  {"key": key, "from": current, "to": target})
