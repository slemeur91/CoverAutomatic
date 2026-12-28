"""Applying rule positions and tilts to the covers.

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from . import coordinator_common as common
from . import i18n
from .const import (
    CLOSE_FEATURE_FLAG,
    LOG_EVENT_POSITION,
    OPEN_FEATURE_FLAG,
    SET_POSITION_FEATURE_FLAG,
    TILT_COMMAND_DELAY,
    TILT_FEATURE_FLAG,
)
from .coordinator_common import (
    MANUAL_OVERRIDE_TOLERANCE,
)
from .models import CoverStatus

# Same logger as the coordinator: the split does not change the log names
_LOGGER = logging.getLogger(__package__ + ".coordinator")


@dataclass(slots=True)
class _RuleMove:
    """What the rules ask of one cover in an apply cycle (raw positions)."""

    entity_id: str
    cover_data: dict[str, Any]
    cover_raw: dict[str, Any]
    state: Any
    status: CoverStatus
    safety: bool
    delayed: bool  # random delay of the scenario still running
    current: int
    target: int
    order: tuple[str | None, int]  # (winning rule id, target)
    must_send: bool  # even if the cover seems to be in place
    own_target_change: bool = False  # new target during our own move


class ApplyMixin:
    """Applying rule positions and tilts to the covers."""

    def _sync_tilt_from_state(self, entity_id: str, state: Any) -> None:
        """Sync _last_tilt_positions from cover state attributes."""
        tilt_val = state.attributes.get("current_tilt_position")
        if tilt_val is not None:
            try:
                self._last_tilt_positions[entity_id] = int(tilt_val)
            except (ValueError, TypeError):
                pass

    @staticmethod
    def _raw_position(state: Any) -> int | None:
        """HA position of a cover state (raw, not inverted).

        Covers without a current_position attribute (open/close only) are
        read from their state instead of being taken for closed (0).
        """
        value = state.attributes.get("current_position")
        if value is None:
            return {"open": 100, "closed": 0}.get(state.state)
        try:
            return int(value)
        except (ValueError, TypeError):
            return None

    def _supports_set_position(self, entity_id: str) -> bool:
        """Whether a cover accepts set_cover_position.

        Covers that only support open/close (some RTS / relay covers) must
        get open_cover / close_cover instead; set_cover_position is rejected
        by them. Without a supported_features attribute the cover is assumed
        to support positions (previous behaviour).
        """
        state = self.hass.states.get(entity_id)
        if state is None:
            return True
        features = state.attributes.get("supported_features")
        if isinstance(features, bool) or not isinstance(features, int):
            return True
        return bool(features & SET_POSITION_FEATURE_FLAG)

    def _effective_position(self, entity_id: str, position: int) -> int:
        """Raw position a command really reaches (open/close-only: 0 or 100)."""
        if self._supports_set_position(entity_id):
            return position
        return 100 if position >= 50 else 0

    def _to_raw(self, entity_id: str, cover_raw: dict[str, Any], position: int) -> int:
        """Raw position the cover reaches for a position on the rules' scale.

        Inverted covers are mirrored; open/close-only covers reach 0 or 100.
        """
        if cover_raw.get("inverted", False):
            position = 100 - position
        return self._effective_position(entity_id, position)

    @staticmethod
    def _to_raw_tilt(cover_raw: dict[str, Any], tilt: int) -> int:
        """Raw tilt for a tilt on the rules' scale (inverted slats mirrored)."""
        return 100 - tilt if cover_raw.get("inverted_tilt", False) else tilt

    def _end_stop_by_command(self, entity_id: str, position: int) -> bool:
        """Whether open_cover / close_cover replaces a raw 100 % / 0 % position.

        For covers with the option always_send: some integrations ignore
        set_cover_position when they believe the cover is already there, but
        always execute open and close.
        """
        feature = {0: CLOSE_FEATURE_FLAG, 100: OPEN_FEATURE_FLAG}.get(position)
        if feature is None or not (self.storage.get_cover_raw(entity_id) or {}).get("always_send"):
            return False
        state = self.hass.states.get(entity_id)
        features = state.attributes.get("supported_features") if state is not None else None
        # Without the attribute, open and close are assumed (base cover commands)
        return not isinstance(features, int) or bool(features & feature)

    def _position_call(self, entity_id: str, position: int) -> Any:
        """Service call moving a cover to a raw position (awaitable).

        Open/close-only covers are opened from 50 % up, closed below. Covers
        that do not report their real position are opened / closed for 100 % /
        0 % (see _end_stop_by_command).
        """
        if self._ha_stopping:
            _LOGGER.debug("[%s] Home Assistant stopping: command to %d%% dropped", entity_id, position)
            return asyncio.sleep(0)
        # Diagnostics of a later manual pause: time of this command, and the
        # first position the cover reports after it (see _record_motion)
        self._runtime_dict("_command_sent_at")[entity_id] = common.time_mod.monotonic()
        self._runtime_dict("_first_report").pop(entity_id, None)
        if self._supports_set_position(entity_id) and not self._end_stop_by_command(entity_id, position):
            return self.hass.services.async_call(
                "cover", "set_cover_position",
                {"entity_id": entity_id, "position": position},
                blocking=False,
            )
        service = "open_cover" if position >= 50 else "close_cover"
        return self.hass.services.async_call(
            "cover", service, {"entity_id": entity_id}, blocking=False,
        )

    async def _async_send_position(self, entity_id: str, position: int) -> None:
        """Send a raw position to a cover (see _position_call)."""
        await self._position_call(entity_id, position)

    def _get_current_position(self, entity_id: str) -> int | None:
        """Get current cover position (handles inverted covers)."""
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unavailable", "unknown"):
            return None
        pos = self._raw_position(state)
        if pos is None:
            return None
        cover_raw = self.storage.get_cover_raw(entity_id)
        if cover_raw and cover_raw.get("inverted", False):
            pos = 100 - pos
        return pos

    async def async_apply_positions(self) -> None:
        """Apply calculated positions to covers with hysteresis.

        Serialised: an apply cycle sleeping in the command stagger must not
        interleave with the next one (a stale target could be sent after a
        newer one, or both cycles command the same cover).
        """
        if self._apply_lock is None:
            self._apply_lock = asyncio.Lock()
        async with self._apply_lock:
            await self._async_apply_positions_locked()

    async def _async_apply_positions_locked(self) -> None:
        """Apply calculated positions (caller holds the apply lock).

        Per cover: what the rules ask (_rule_move), whether it may be commanded
        now (_may_command), the hysteresis (_held_by_hysteresis), the command.
        """
        if not self.data or self._ha_stopping:
            return

        now = common.dt_util.now().timestamp()
        command_sent = False

        for entity_id, cover_data in self.data.get("covers", {}).items():
            move = self._rule_move(entity_id, cover_data)
            if move is None or not self._may_command(move) or self._held_by_hysteresis(move, now):
                continue
            position_changed = move.current != move.target or move.must_send
            if position_changed:
                if command_sent and not await self._stagger(move):
                    continue
                await self._command_move(move, now)
                command_sent = True
            else:
                self._hysteresis_info[entity_id] = None
                self._accept_position(move)

            self._apply_rule_tilt(entity_id, move.cover_raw, cover_data, position_changed)

    def _rule_move(self, entity_id: str, cover_data: dict[str, Any]) -> _RuleMove | None:
        """What the rules ask of a cover, None when they do not command it now."""
        # Use live status from _cover_states instead of snapshot
        status = self._cover_states.get(entity_id, CoverStatus.AUTO)
        # A safety rule also drives paused/manual/wind covers (never LOCKED)
        safety = cover_data.get("safety") is True and status != CoverStatus.LOCKED
        # Lost command of a lock, vent or wind protection
        if self._check_protection(entity_id, status):
            return None
        # New rule in a scenario with a random delay: not applied yet
        delayed = self._update_random_delay(entity_id, cover_data, status, safety)
        target = cover_data.get("target_position")
        if status not in (CoverStatus.AUTO, CoverStatus.VENTING) and not safety:
            # A new protective/paused state supersedes a pending
            # protective-exit bypass -- drop it so it cannot skip the
            # time hysteresis on an unrelated move later.
            self._post_protective_exit.discard(entity_id)
            self._release_order(entity_id)
            self._hysteresis_info[entity_id] = None
            if target is not None:
                _LOGGER.debug("[%s] No command: status %s", entity_id, status.value)
            return None

        if target is None:
            self._release_order(entity_id)
            self._hysteresis_info[entity_id] = None
            return None

        cover_raw = self.storage.get_cover_raw(entity_id)
        # Integration reload pending or running: commanded again after it
        if cover_raw is None or self._reload_held(entity_id):
            return None

        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unavailable", "unknown"):
            self._drop_resend(entity_id)
            return None

        # Skip covers that are physically moving. HmIP-style actuators keep
        # reporting the pre-move position until travel finishes; for a long
        # move whose travel time exceeds SETTLE_TIME, the override check
        # (_moved_by_hand) would misread that stale position as a manual
        # override and falsely PAUSE the cover. _pending_settle is left intact
        # so the post-settle sync runs once the cover reports its final position.
        if state.state in ("opening", "closing"):
            return None

        current = self._raw_position(state)
        if current is None:
            return None

        target = self._rule_raw_target(entity_id, cover_raw, target, status)
        # Cover not reporting its real position (option) or resend asked:
        # command it even if it seems to be in place
        order = (cover_data.get("matching_rule_id"), target)
        return _RuleMove(
            entity_id=entity_id, cover_data=cover_data, cover_raw=cover_raw, state=state,
            status=status, safety=safety, delayed=delayed, current=current, target=target,
            order=order, must_send=self._must_send(entity_id, cover_raw, order),
        )

    def _rule_raw_target(
        self, entity_id: str, cover_raw: dict[str, Any], target: int, status: CoverStatus
    ) -> int:
        """Raw position to command for a rule's position."""
        # Enforce vent minimum position (logical, before inversion)
        if status == CoverStatus.VENTING:
            vent_min = self._cover_val(cover_raw, "vent_position")
            if target < vent_min:
                _LOGGER.debug("[%s] VENTING: clamped %d%% -> %d%% (vent min)", entity_id, target, vent_min)
                target = vent_min
        # Open/close-only covers: compare with 0 or 100, otherwise an
        # intermediate target is re-commanded every cycle.
        return self._to_raw(entity_id, cover_raw, target)

    def _accept_position(self, move: _RuleMove) -> None:
        """The position the cover reports becomes the expected one."""
        self._last_positions[move.entity_id] = move.current
        self._sync_tilt_from_state(move.entity_id, move.state)

    def _may_command(self, move: _RuleMove) -> bool:
        """Whether the cover may be commanded in this cycle.

        Not while it moves or settles, after a manual move (paused here), a
        lost command (sent again here), during the random delay of its rule or
        when its window may be open.
        """
        entity_id = move.entity_id
        # Our own target changed (rule / scenario / rule disabled / rule
        # edited) while the cover is still travelling to the position this
        # cycle commanded before. The stale position it reports is not a
        # manual override: send the new target right away instead of
        # waiting for the settle time and misreading the travel.
        expected_before = self._last_positions.get(entity_id)
        move.own_target_change = (
            not move.delayed
            and entity_id in self._pending_settle
            and expected_before is not None
            and self._last_sent_target.get(entity_id) == expected_before
            and move.target != expected_before
        )
        if move.own_target_change:
            _LOGGER.info(
                "[%s] Target changed during travel (%d%% -> %d%%), re-commanding",
                entity_id, expected_before, move.target,
            )
            self._pending_settle.discard(entity_id)

        # A cover that moved a moment ago without reaching where we left
        # it: wait until it is still before judging or commanding it.
        # Its next reports either show a manual move (paused by the
        # state handler) or our own slow move arriving -- commanding it
        # now could send it back while someone is opening it.
        if not move.safety and not move.own_target_change and self._moving_on_its_own(entity_id, move.current):
            _LOGGER.debug("[%s] Cover moved a moment ago: waiting until it is still", entity_id)
            return False

        if self._settling(move) or self._moved_by_hand(move):
            return False

        if move.delayed:
            self._hysteresis_info[entity_id] = None
            self._accept_position(move)
            return False

        # Window state unknown (lock sensor unavailable, e.g. after a
        # restart): never lower the cover below its lock position.
        # A cover whose position is not trusted counts as fully open.
        fully_open = 0 if move.cover_raw.get("inverted", False) else 100
        if self._blocked_by_unknown_lock(
            entity_id, move.cover_raw, move.target, fully_open if move.must_send else move.current
        ):
            self._drop_resend(entity_id)
            self._hysteresis_info[entity_id] = None
            return False
        return True

    def _settling(self, move: _RuleMove) -> bool:
        """Whether the cover still settles after our last command (vent/lock moves, rule commands).

        Once the settle time is over, a lost command is sent again (True) and
        a cover close enough to its target is accepted where it is.
        """
        entity_id = move.entity_id
        if entity_id not in self._pending_settle:
            return False
        last_command = self._last_command_time.get(entity_id, 0)
        if (common.time_mod.monotonic() - last_command) < self._settle_time(entity_id):
            return True
        # Settle time passed: check if position deviated significantly (manual override)
        self._pending_settle.discard(entity_id)
        expected = self._last_positions.get(entity_id)
        threshold = self._cover_val(move.cover_raw, "min_position_change")
        if expected is not None and abs(move.current - expected) > threshold:
            _LOGGER.debug(
                "[%s] Post-settle: large deviation %d%% vs expected %d%%",
                entity_id, move.current, expected,
            )
            # Not moved at all: lost command, resent (not a manual move).
            # Else no sync: _moved_by_hand detects the manual move.
            return self._resend_if_lost(entity_id, move.current)
        self._accept_position(move)
        _LOGGER.debug("[%s] Post-settle sync: position %d%%", entity_id, move.current)
        return False

    def _moved_by_hand(self, move: _RuleMove) -> bool:
        """Pause a cover moved by hand, when the state handler missed it (settle time)."""
        entity_id = move.entity_id
        expected = self._last_positions.get(entity_id)
        if (
            move.own_target_change
            or move.safety
            or expected is None
            or abs(move.current - expected) < MANUAL_OVERRIDE_TOLERANCE
            or (common.time_mod.monotonic() - self._last_command_time.get(entity_id, 0))
            < self._settle_time(entity_id)
            or entity_id in self._pending_settle
            or move.status not in (CoverStatus.AUTO, CoverStatus.VENTING)
        ):
            return False
        cover = self.storage.covers.get(entity_id)
        if not cover or not cover.auto_enabled:
            return False
        details = self._override_details(entity_id, expected, move.current)
        _LOGGER.info(
            "[%s] Manual override detected in apply cycle (expected %d, got %d, "
            "first report after last command: %s %% after %s s)",
            entity_id, expected, move.current,
            details.get("first_position"), details.get("first_after"),
        )
        self.pause_cover(cover, details=details)
        return True

    def _held_by_hysteresis(self, move: _RuleMove, now: float) -> bool:
        """Whether the minimum change or the minimum time holds the position back.

        The position is then accepted, but a tilt-only change of the rule must
        still reach the slats.
        """
        entity_id = move.entity_id
        if self._change_too_small(move):
            reason = "position"
        elif self._change_too_soon(move, now):
            reason = "time"
        else:
            # Past the time-hysteresis check: consume the one-shot bypass.
            self._post_protective_exit.discard(entity_id)
            return False
        self._hysteresis_info[entity_id] = reason
        self._accept_position(move)
        self._apply_rule_tilt(entity_id, move.cover_raw, move.cover_data, position_changed=False)
        return True

    def _change_too_small(self, move: _RuleMove) -> bool:
        """Hysteresis: minimum position change.

        Fully open/closed targets are honoured once even below min_change:
        otherwise a cover resting a few percent short of an end stop (e.g. 3%
        vs 0%) would never reach it. Once that end stop has been commanded,
        normal hysteresis applies again so a motor that settles at 1% is not
        re-commanded forever.
        """
        min_change = self._cover_val(move.cover_raw, "min_position_change")
        position_diff = abs(move.current - move.target)
        # An end stop, or a safety rule's new target, is sent once regardless
        pending = (move.target in (0, 100) or move.safety) and (
            self._last_sent_target.get(move.entity_id) != move.target
        )
        if not 0 < position_diff < min_change or pending or move.must_send:
            return False
        _LOGGER.debug(
            "Skipping %s: position change %d < min %d",
            move.entity_id, position_diff, min_change
        )
        return True

    def _change_too_soon(self, move: _RuleMove, now: float) -> bool:
        """Hysteresis: minimum time between changes.

        Skipped on rule change (semantic state change like Day -> Night) OR
        when the cover just exited a protective status (LOCKED / VENTING) --
        otherwise a long min_time_between_changes leaves the cover at
        vent/lock position long after the sensor cleared.
        """
        entity_id = move.entity_id
        min_time = self._cover_val(move.cover_raw, "min_time_between_changes")
        last_change = move.cover_raw.get("last_position_change")
        rule_changed = (
            entity_id in self._last_move_rule
            and move.order[0] != self._last_move_rule[entity_id]
        )
        if (
            move.current == move.target
            or not last_change
            or (now - last_change) >= min_time
            or rule_changed
            or entity_id in self._post_protective_exit
            or move.own_target_change
            or move.safety
            or move.must_send
        ):
            return False
        _LOGGER.debug(
            "Skipping %s: only %ds since last change (min %ds)",
            entity_id, int(now - last_change), min_time
        )
        return True

    async def _stagger(self, move: _RuleMove) -> bool:
        """Wait between the commands of two covers; False when no longer valid.

        The status may have changed meanwhile (manual pause, window opened,
        wind): don't send a stale command.
        """
        stagger = self.storage.command_stagger
        if stagger <= 0:
            return True
        entity_id = move.entity_id
        await asyncio.sleep(stagger)
        if (
            (not move.safety and (self._wind_applies_to(entity_id) or not self.storage.enabled))
            or self._cover_states.get(entity_id, CoverStatus.AUTO) != move.status
        ):
            _LOGGER.debug("[%s] Status changed during stagger, skipping command", entity_id)
            return False
        return True

    async def _command_move(self, move: _RuleMove, now: float) -> None:
        """Send the position of the rule, and remember it as the expected one."""
        entity_id, current, target = move.entity_id, move.current, move.target
        rule_id = move.order[0]
        resent = current == target
        _LOGGER.info(
            "[%s] Moving %d%% -> %d%%%s", entity_id, current, target,
            " (sent again)" if resent else "",
        )
        self._order_sent(entity_id, move.order)
        self._hysteresis_info[entity_id] = None
        self._last_positions[entity_id] = target
        self._last_sent_target[entity_id] = target
        self._last_command_time[entity_id] = common.time_mod.monotonic()
        self._forget_protection(entity_id)
        self._move_start[entity_id] = (common.time_mod.monotonic(), current, target)
        self._runtime_set("_moved_since_command").discard(entity_id)
        self._last_move_rule[entity_id] = rule_id
        self._pending_settle.add(entity_id)
        # A new command: lost-command resends start from zero
        if self._lost_command_retries:
            self._lost_command_retries.pop(entity_id, None)
        self._log(
            LOG_EVENT_POSITION, entity_id,
            f"{target}% sent again" if resent else f"{current}% -> {target}%",
            {"key": "position_resent" if resent else "position", "from": current, "to": target,
             "rule_id": rule_id},
        )
        rule_obj = self.storage.rules.get(rule_id) if rule_id else None
        if resent:
            logbook_msg = i18n.text(self.hass, "resent", to_pos=target)
        elif rule_obj:
            logbook_msg = i18n.text(
                self.hass, "moved_rule",
                from_pos=current, to_pos=target, rule=rule_obj.name,
            )
        else:
            logbook_msg = i18n.text(
                self.hass, "moved", from_pos=current, to_pos=target
            )
        self._logbook(logbook_msg, entity_id)
        await self._async_send_position(entity_id, target)
        self.storage.update_cover_last_change(entity_id, now)

    def _apply_rule_tilt(
        self,
        entity_id: str,
        cover_raw: dict[str, Any],
        cover_data: dict[str, Any],
        position_changed: bool,
    ) -> None:
        """Send the rule's tilt when it differs (after a move with a delay)."""
        target_tilt = cover_data.get("target_tilt_position")
        if target_tilt is None:
            return
        if not (cover_raw.get("supports_tilt", False) and self._supports_tilt(entity_id)):
            return
        actual_tilt = self._to_raw_tilt(cover_raw, target_tilt)
        last_tilt = self._last_tilt_positions.get(entity_id)
        # Always re-send after a position move: most venetian blind
        # actuators reset the slat angle while travelling, so an
        # unchanged target tilt would otherwise be lost.
        away = last_tilt is None or abs(actual_tilt - last_tilt) > MANUAL_OVERRIDE_TOLERANCE
        if position_changed or not away:
            self._tilt_orders().pop(entity_id, None)
        if position_changed or (
            away and self._tilt_to_send(entity_id, (cover_data.get("matching_rule_id"), actual_tilt), last_tilt)
        ):
            self._last_tilt_positions[entity_id] = actual_tilt
            tilt_delay = TILT_COMMAND_DELAY if position_changed else 0
            if not position_changed:
                self._last_command_time[entity_id] = common.time_mod.monotonic()
            self._schedule_tilt(entity_id, actual_tilt, tilt_delay)

    def _supports_tilt(self, entity_id: str) -> bool:
        """Check if a cover entity supports tilt via HA features."""
        state = self.hass.states.get(entity_id)
        if state is None:
            return False
        features = state.attributes.get("supported_features", 0)
        return bool(features & TILT_FEATURE_FLAG)

    def _schedule_tilt(
        self, entity_id: str, tilt: int, delay: float
    ) -> None:
        """Schedule a tilt command, cancelling any pending one for the same cover."""
        old_task = self._tilt_tasks.get(entity_id)
        if old_task and not old_task.done():
            old_task.cancel()
        self._tilt_tasks[entity_id] = self.hass.async_create_task(
            self._send_tilt_delayed(entity_id, tilt, delay)
        )

    async def _send_tilt_delayed(
        self, entity_id: str, tilt: int, delay: float
    ) -> None:
        """Send tilt command after optional delay."""
        try:
            if delay > 0:
                await asyncio.sleep(delay)
            if self._ha_stopping:
                return
            self._last_command_time[entity_id] = common.time_mod.monotonic()
            await self.hass.services.async_call(
                "cover",
                "set_cover_tilt_position",
                {"entity_id": entity_id, "tilt_position": tilt},
                blocking=False,
            )
        except Exception as err:
            _LOGGER.exception("Failed to send tilt to %s: %s", entity_id, err)
        finally:
            # Clean up task reference (guard against cancelled task clearing new ref)
            if self._tilt_tasks.get(entity_id) is asyncio.current_task():
                del self._tilt_tasks[entity_id]
