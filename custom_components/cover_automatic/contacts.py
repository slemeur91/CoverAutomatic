"""Window sensors: lock, venting, unknown or missing sensors.

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

import logging
from typing import Any

from . import coordinator_common as common
from . import i18n
from .const import (
    BINARY_SENSOR_ON_STATES,
    LOG_EVENT_STATUS,
    TILT_COMMAND_DELAY,
)
from .coordinator_common import (
    _UNUSABLE_STATES,
    MANUAL_OVERRIDE_TOLERANCE,
)
from .models import CoverStatus

# Same logger as the coordinator: the split does not change the log names
_LOGGER = logging.getLogger(__package__ + ".coordinator")


class ContactsMixin:
    """Window sensors: lock, venting, unknown or missing sensors."""

    def _expect_protective_move(self, entity_id: str, raw_position: int) -> None:
        """Register a move commanded by a protection (lock, vent, wind).

        Its end must not be read as a manual move, also when the protection
        ends while the cover is still travelling (pending settle, see
        _sync_expected_position).
        """
        self._last_positions[entity_id] = raw_position
        self._last_command_time[entity_id] = common.time_mod.monotonic()
        self._pending_settle.add(entity_id)

    def _lock_open_window(self, entity_id: str, cover_raw: dict[str, Any]) -> None:
        """Lock a cover whose window is open (lock position, or held in place)."""
        lock_pos = self._cover_val(cover_raw, "lock_position")
        # A cover on its way down (rule just applied) must not end up closed
        # in front of the open window, even if it still reports "open"
        lowest = current = self._get_current_position(entity_id)
        under_way = self._logical_under_way(entity_id, cover_raw)
        if current is not None and under_way is not None:
            lowest = min(current, under_way)
        if self._lock_moves(cover_raw, lowest, lock_pos):
            lock_tilt = self._cover_val(cover_raw, "lock_tilt_position")
            self._lock_cover(entity_id, lock_pos, lock_tilt=lock_tilt)
        else:
            if entity_id not in self._pre_lock_states:
                prev = self._cover_states.get(entity_id, CoverStatus.AUTO)
                self._pre_lock_states[entity_id] = (
                    CoverStatus.AUTO if prev in (CoverStatus.PAUSED, CoverStatus.WIND_PROTECTED) else prev
                )
            self._lock_in_place(entity_id, cover_raw)
            self._notify_entities()

    def _keeps_lock_sensor_unknown(self, entity_id: str, cover_raw: dict[str, Any]) -> bool:
        """Whether a LOCKED cover must stay locked: its window state is unknown.

        Never close a cover on a possibly open window: an unavailable lock
        sensor is not "closed".
        """
        return (
            self._cover_states.get(entity_id) == CoverStatus.LOCKED
            and self._is_sensor_unknown(cover_raw, "lock_sensor")
        )

    def _is_sensor_open(self, cover_raw: dict[str, Any], key: str) -> bool:
        """Check if a binary sensor (lock/vent) for a cover is open."""
        sensor = cover_raw.get(key)
        if not sensor:
            return False
        sensor_state = self.hass.states.get(sensor)
        if sensor_state is None:
            return False
        return sensor_state.state in BINARY_SENSOR_ON_STATES

    def _is_sensor_unknown(self, cover_raw: dict[str, Any], key: str) -> bool:
        """Check if a configured lock/vent sensor has no usable state.

        "unavailable" / "unknown" always count as unknown (possibly open
        window). A sensor entity that does not exist at all (state None) is
        only unknown during the startup grace period, while integrations are
        still loading: afterwards it was renamed or removed and would block
        the cover forever (restored LOCKED never released, moves down never
        sent), so it is treated like no sensor configured.
        """
        sensor = cover_raw.get(key)
        if not sensor:
            return False
        sensor_state = self.hass.states.get(sensor)
        if sensor_state is None:
            return self._in_startup_grace()
        return sensor_state.state in _UNUSABLE_STATES

    def _track_missing_lock_sensor(self, entity_id: str, cover_raw: dict[str, Any]) -> None:
        """Log once per cover that its lock sensor entity no longer exists.

        Such a sensor is ignored after the grace period (_is_sensor_unknown):
        the activity log tells the user why the window lock no longer acts.
        Logged again only after the sensor came back and disappeared again.
        """
        missing = self._runtime_set("_lock_sensor_missing")
        sensor = cover_raw.get("lock_sensor")
        if (
            not sensor
            or self.hass.states.get(sensor) is not None
            or self._in_startup_grace()
        ):
            missing.discard(entity_id)
            return
        if entity_id in missing:
            return
        missing.add(entity_id)
        _LOGGER.warning(
            "[%s] Lock sensor %s does not exist: window lock ignored", entity_id, sensor
        )
        self._log(LOG_EVENT_STATUS, entity_id, f"Lock sensor {sensor} missing, ignored",
                  {"key": "lock_sensor_missing", "sensor": sensor})

    def _handle_contact_sensor_change(  # noqa: C901 -- complexity 29, to reduce (see CHANGELOG 2.1.3)
        self,
        sensor_id: str,
        lock_covers: list[str],
        vent_covers: list[str],
        old_state: Any,
        new_state: Any,
    ) -> None:
        """Handle contact sensor state changes (lock or vent)."""
        if new_state is None:
            return

        if old_state is not None and old_state.state not in _UNUSABLE_STATES:
            self._contact_open[sensor_id] = old_state.state in BINARY_SENSOR_ON_STATES

        if new_state.state in ("unavailable", "unknown"):
            _LOGGER.warning("[%s] Sensor unavailable, ignoring state change", sensor_id)
            return

        is_open = new_state.state in BINARY_SENSOR_ON_STATES
        # Compared with the last readable state, also across an unreadable
        # gap: a reconnect (unavailable -> off) or an attribute-only update
        # is nothing at the window, a real change while unreadable is one.
        was_open = self._contact_open.get(sensor_id)
        self._contact_open[sensor_id] = is_open
        if was_open == is_open:
            _LOGGER.debug("[%s] Contact sensor report without change (%s), ignored", sensor_id, new_state.state)
            return
        # Without any readable state before (first report after a restart),
        # the report cannot tell a change: acting on it would e.g. end a
        # manual pause. The vent side is left to the periodic status sync.
        if was_open is None and vent_covers:
            _LOGGER.debug("[%s] Vent sensor first report (%s), left to sync", sensor_id, new_state.state)
            vent_covers = []

        # Cache sensor states to avoid repeated hass.states.get() calls
        sensor_state_cache: dict[str, bool] = {}

        def is_sensor_open_cached(cover_raw: dict[str, Any], key: str) -> bool:
            sensor = cover_raw.get(key)
            if not sensor:
                return False
            if sensor not in sensor_state_cache:
                state = self.hass.states.get(sensor)
                sensor_state_cache[sensor] = (
                    state is not None and state.state in BINARY_SENSOR_ON_STATES
                )
            return sensor_state_cache[sensor]

        # Handle lock sensor covers (window open -> fully open)
        # Lock sensor always has priority - override even if already locked by vent
        for cover_id in lock_covers:
            cover_raw = self.storage.get_cover_raw(cover_id)
            if cover_raw is None:
                continue

            if is_open:
                self._lock_open_window(cover_id, cover_raw)
            elif self._cover_states.get(cover_id) == CoverStatus.LOCKED and self._wind_applies(cover_raw):
                # Window closed during a storm: back to the wind protection
                # (this cover only).
                self._protect_one_from_wind(cover_id, cover_raw)
                self._notify_entities()
            elif self._cover_states.get(cover_id) == CoverStatus.LOCKED:
                # Only unlock if vent sensor is also not open
                if not is_sensor_open_cached(cover_raw, "vent_sensor"):
                    _LOGGER.debug("[%s] Lock sensor %s closed -> unlocking", cover_id, sensor_id)
                    self._unlock_cover(cover_id)
                else:
                    # Move to vent position if currently below it
                    self._pre_lock_states.pop(cover_id, None)
                    self._enter_venting(
                        cover_id, cover_raw, f"window {sensor_id} closed, vent still open"
                    )
                    self._notify_entities()

        # Handle vent sensor covers (vent open -> min position, automation continues)
        for cover_id in vent_covers:
            cover_raw = self.storage.get_cover_raw(cover_id)
            if cover_raw is None:
                continue

            # Skip if lock sensor is open (lock has priority)
            if is_sensor_open_cached(cover_raw, "lock_sensor"):
                continue
            # A tilted window does not override the wind protection
            if self._wind_applies(cover_raw):
                continue

            current_status = self._cover_states.get(cover_id, CoverStatus.AUTO)

            if is_open and current_status == CoverStatus.PAUSED:
                # A (manual) pause is kept, like the periodic sync does: a
                # window tilted for a few seconds must not cancel it. Only
                # the airflow is ensured (raised to the vent position when
                # below); the pause timer is unchanged.
                _LOGGER.debug(
                    "[%s] Vent sensor %s open while paused: pause kept", cover_id, sensor_id,
                )
                self._raise_to_vent_floor(cover_id, cover_raw)
            elif is_open and current_status not in (CoverStatus.LOCKED, CoverStatus.VENTING):
                # Move up to vent_position if currently below it
                self._enter_venting(cover_id, cover_raw, f"vent sensor {sensor_id} open")
                self._notify_entities()
            elif not is_open and current_status == CoverStatus.VENTING:
                # A PAUSED cover stays PAUSED (pause timer unchanged): the
                # vent sensor closing is no reason to end a manual pause.
                # Mirror the _sync_cover_statuses branch: a cover with automation
                # disabled returns to MANUAL, not AUTO, so the refresh triggered
                # below does not run an AUTO apply cycle (which could move a
                # disabled cover) before the next sync would correct the status.
                target = (
                    CoverStatus.AUTO
                    if cover_raw.get("auto_enabled", True)
                    else CoverStatus.MANUAL
                )
                _LOGGER.info(
                    "[%s] Vent sensor %s closed: %s -> %s",
                    cover_id, sensor_id, current_status.value, target.value,
                )
                self._log(LOG_EVENT_STATUS, cover_id, f"{current_status.value} -> {target.value}",
                          {"key": "status_change", "from": current_status.value,
                           "to": target.value, "sensor": sensor_id})
                self._cover_states[cover_id] = target
                self.storage.update_cover_status(cover_id, target.value, None)
                self._sync_expected_position(cover_id)
                # Mark for one-shot time-hysteresis bypass so the next apply
                # cycle re-applies the matching rule even when
                # min_time_between_changes has not elapsed.
                self._post_protective_exit.add(cover_id)
                self._notify_entities()
                self._request_refresh()

        # Pre-lock statuses may have changed (lock/unlock): persist them now
        # rather than at the next sync cycle.
        self._persist_runtime_state()

    @staticmethod
    def _lock_moves(cover_raw: dict[str, Any], current: int | None, lock_pos: int) -> bool:
        """Whether locking moves the cover to its lock position.

        With lock_hold_position the cover stays where it is (no position or
        tilt command); otherwise it only moves up to lock_pos, never down.
        """
        if cover_raw.get("lock_hold_position"):
            return False
        return current is None or current < lock_pos

    def _lock_in_place(
        self, entity_id: str, cover_raw: dict[str, Any], *, sensor_unknown: bool = False
    ) -> None:
        """Set a cover LOCKED without moving it (hold option or already above).

        With sensor_unknown the window state is unknown (sensor unavailable)
        rather than open: the cover is held as a precaution. The caller
        records the pre-lock state.
        """
        prev = self._cover_states.get(entity_id, CoverStatus.AUTO)
        self._cover_states[entity_id] = CoverStatus.LOCKED
        self.storage.update_cover_status(entity_id, CoverStatus.LOCKED.value, None)
        self._sync_expected_position(entity_id)
        if prev == CoverStatus.LOCKED:
            return
        current = self._get_current_position(entity_id)
        sensor = cover_raw.get("lock_sensor")
        _LOGGER.info(
            "[%s] Window %s %s: %s -> locked (kept at %s%%)",
            entity_id, sensor, "state unknown" if sensor_unknown else "open", prev.value, current,
        )
        self._log(LOG_EVENT_STATUS, entity_id, f"{prev.value} -> locked (kept at {current}%)",
                  {"key": "status_change", "from": prev.value, "to": "locked",
                   "sensor": sensor, "position": current, "kept": True})

    def _raise_to_vent_floor(self, entity_id: str, cover_raw: dict[str, Any]) -> bool:
        """Raise a cover below its vent position to it (with the vent tilt).

        A cover travelling on our command counts for where it is going.
        Returns True when a command was sent; otherwise the expected
        position is synced (see _sync_expected_position). Does not change the status:
        shared by _enter_venting and by a paused cover whose vent opens (the
        pause is kept, only the airflow is ensured).
        """
        vent_pos = self._cover_val(cover_raw, "vent_position")
        current = self._get_current_position(entity_id)
        under_way = self._logical_under_way(entity_id, cover_raw)
        if current is None or (current if under_way is None else under_way) >= vent_pos:
            self._sync_expected_position(entity_id)
            return False
        actual = self._to_raw(entity_id, cover_raw, vent_pos)
        self._expect_protective_move(entity_id, actual)
        # The apply cycle does not send it a second time (see _must_send)
        self._runtime_dict("_vent_sent")[entity_id] = actual
        self.hass.async_create_task(self._position_call(entity_id, actual))
        vent_tilt = self._cover_val(cover_raw, "vent_tilt_position")
        if (
            isinstance(vent_tilt, int)
            and not isinstance(vent_tilt, bool)
            and cover_raw.get("supports_tilt", False)
        ):
            actual_tilt = self._to_raw_tilt(cover_raw, vent_tilt)
            self._last_tilt_positions[entity_id] = actual_tilt
            self._schedule_tilt(entity_id, actual_tilt, TILT_COMMAND_DELAY)
        return True

    def _enter_venting(self, entity_id: str, cover_raw: dict[str, Any], reason: str) -> None:
        """Set a cover VENTING, raising it to the vent position when below.

        When the cover is raised, the vent tilt (slats) is sent after the
        move like the lock tilt, so the configured airflow angle is applied.
        """
        prev = self._cover_states.get(entity_id, CoverStatus.AUTO)
        vent_pos = self._cover_val(cover_raw, "vent_position")
        current = self._get_current_position(entity_id)
        if self._raise_to_vent_floor(entity_id, cover_raw):
            detail = f"moving {current}% -> {vent_pos}%"
        else:
            detail = f"kept at {current}%, min {vent_pos}%"
        self._cover_states[entity_id] = CoverStatus.VENTING
        self.storage.update_cover_status(entity_id, CoverStatus.VENTING.value, None)
        if prev == CoverStatus.VENTING:
            return
        _LOGGER.info("[%s] %s: %s -> venting (%s)", entity_id, reason, prev.value, detail)
        self._log(LOG_EVENT_STATUS, entity_id, f"{prev.value} -> venting ({detail})",
                  {"key": "status_change", "from": prev.value, "to": "venting",
                   "sensor": cover_raw.get("vent_sensor"), "position": vent_pos})

    def _lock_cover(
        self, entity_id: str, lock_position: int, *, lock_tilt: int | None = None
    ) -> None:
        """Lock a cover due to open contact sensor."""
        # Save previous state for restoration after unlock
        # If paused, save as AUTO (pause cancelled by lock priority)
        if entity_id not in self._pre_lock_states:
            prev = self._cover_states.get(entity_id, CoverStatus.AUTO)
            self._pre_lock_states[entity_id] = CoverStatus.AUTO if prev == CoverStatus.PAUSED else prev
        prev_status = self._cover_states.get(entity_id, CoverStatus.AUTO)
        self._cover_states[entity_id] = CoverStatus.LOCKED
        prev_val = self._pre_lock_states.get(entity_id, CoverStatus.AUTO).value
        cover_raw = self.storage.get_cover_raw(entity_id)
        sensor = cover_raw.get("lock_sensor") if cover_raw else None
        _LOGGER.info(
            "[%s] Window %s open: %s -> locked, moving to %s%%",
            entity_id, sensor, prev_status.value, lock_position,
        )
        self._log(LOG_EVENT_STATUS, entity_id, f"{prev_val} -> locked",
                  {"key": "status_change", "from": prev_val, "to": "locked",
                   "sensor": sensor, "position": lock_position})
        self._logbook(i18n.text(self.hass, "locked", position=lock_position), entity_id)
        self.storage.update_cover_status(entity_id, CoverStatus.LOCKED.value, None)

        # The end of this move is no manual override
        actual_position = self._to_raw(entity_id, cover_raw or {}, lock_position)
        _LOGGER.debug("Locking cover %s at position %s (actual: %s)", entity_id, lock_position, actual_position)
        self._expect_protective_move(entity_id, actual_position)
        self.hass.async_create_task(self._position_call(entity_id, actual_position))

        # Send tilt command if supported and configured
        if lock_tilt is not None and cover_raw and cover_raw.get("supports_tilt", False):
            actual_tilt = self._to_raw_tilt(cover_raw, lock_tilt)
            self._last_tilt_positions[entity_id] = actual_tilt
            self._schedule_tilt(entity_id, actual_tilt, TILT_COMMAND_DELAY)

        self._notify_entities()

    def _unlock_cover(self, entity_id: str) -> None:
        """Unlock a cover when its contact sensors are closed (or removed).

        Only acts on covers that are actually LOCKED or VENTING. A missing
        pre-lock state (e.g. VENTING entered directly, or a sensor removed
        from the cover config) falls back to AUTO instead of leaving the
        cover stuck in its protective status forever.
        """
        current = self._cover_states.get(entity_id)
        if current not in (CoverStatus.LOCKED, CoverStatus.VENTING):
            self._pre_lock_states.pop(entity_id, None)
            return

        self._log(LOG_EVENT_STATUS, entity_id, f"{current.value} -> unlocked",
                  {"key": "status_change", "from": current.value, "to": "unlocked"})
        self._logbook(i18n.text(self.hass, "unlocked"), entity_id)

        cover_raw = self.storage.get_cover_raw(entity_id)
        previous = self._pre_lock_states.pop(entity_id, CoverStatus.AUTO)
        # Restore PAUSED (pause not expired), MANUAL, or VENTING (vent
        # sensor still open); everything else returns to AUTO.
        target = CoverStatus.AUTO
        pause_until = None
        if previous == CoverStatus.PAUSED:
            pause_until = cover_raw.get("pause_until") if cover_raw else None
            if pause_until and common.dt_util.now().timestamp() < pause_until:
                target = CoverStatus.PAUSED
        elif previous == CoverStatus.MANUAL:
            target = CoverStatus.MANUAL
        elif previous == CoverStatus.VENTING:
            if cover_raw and self._is_sensor_open(cover_raw, "vent_sensor"):
                target = CoverStatus.VENTING
        # The automation may have been switched on/off during the lock
        target = self._status_for_automation(target, cover_raw)

        sensors = ", ".join(
            s for s in ((cover_raw or {}).get("lock_sensor"), (cover_raw or {}).get("vent_sensor")) if s
        ) or "-"
        _LOGGER.info(
            "[%s] Window %s closed: %s -> %s (kept at %s%%)",
            entity_id, sensors, current.value, target.value,
            self._get_current_position(entity_id),
        )

        self._cover_states[entity_id] = target
        self.storage.update_cover_status(
            entity_id, target.value, pause_until if target == CoverStatus.PAUSED else None
        )
        # Expected position: where the cover is (or is still going), so
        # neither a finished lock move nor the stop is taken as manual
        self._sync_expected_position(entity_id)
        if target != CoverStatus.AUTO:
            self._notify_entities()
            return
        # One-shot time-hysteresis bypass for the next apply cycle.
        self._post_protective_exit.add(entity_id)
        self._request_refresh()

    def _position_under_way(self, entity_id: str) -> int | None:
        """Raw position the cover is travelling to on our command, None when still.

        The position it reports meanwhile is a stale or mid-travel value.
        None as well once the cover was moved elsewhere or stopped by hand.
        """
        expected = self._last_positions.get(entity_id)
        if entity_id not in self._pending_settle or expected is None or self._arrived(entity_id):
            return None
        if self._left_our_move(entity_id):
            return None
        state = self.hass.states.get(entity_id)
        if state is not None and state.state in ("opening", "closing"):
            return expected
        since = common.time_mod.monotonic() - self._last_command_time.get(entity_id, 0)
        return expected if since < self._settle_time(entity_id) else None

    def _left_our_move(self, entity_id: str) -> bool:
        """Whether the cover left the move of our last command (see _record_departure)."""
        left_at = self._runtime_dict("_left_target").get(entity_id)
        return left_at is not None and left_at == self._last_command_time.get(entity_id, 0)

    def _logical_under_way(self, entity_id: str, cover_raw: dict[str, Any]) -> int | None:
        """_position_under_way on the rules' scale (inverted covers mirrored)."""
        position = self._position_under_way(entity_id)
        return 100 - position if position is not None and cover_raw.get("inverted", False) else position

    def _sync_expected_position(self, entity_id: str) -> None:
        """Expected position when the status changes (pause, protection...).

        Normally the current position: the cover stays where it is. But while
        it is still travelling on our command, the current reading is a stale
        or mid-travel value (e.g. 34 % on the way to 100 %): taking it as the
        expected position made the end of our own move look like a manual
        command, and the cover was paused. The commanded position is kept
        instead; the post-settle check then syncs to where it really stopped.
        A cover already there, or moved elsewhere by hand meanwhile, is not
        waited for: its rule applies at once.
        """
        position = self._position_under_way(entity_id)
        if position is not None:
            _LOGGER.debug("[%s] Status changed during our move: %s%% still expected", entity_id, position)
            return
        if self._arrived(entity_id) or self._left_our_move(entity_id):
            self._pending_settle.discard(entity_id)
        self._update_last_position_from_state(entity_id)

    def _arrived(self, entity_id: str) -> bool:
        """Whether a cover stands still at its expected position."""
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (*_UNUSABLE_STATES, "opening", "closing"):
            return False
        position, expected = self._raw_position(state), self._last_positions.get(entity_id)
        return (
            position is not None and expected is not None
            and abs(position - expected) <= MANUAL_OVERRIDE_TOLERANCE
        )

    def _blocked_by_unknown_lock(
        self, entity_id: str, cover_raw: dict[str, Any], raw_target: int, raw_current: int
    ) -> bool:
        """Whether a move must wait: it closes a cover on a possibly open window.

        While the lock sensor (window contact) is unavailable/unknown the
        window may be open: a cover is never driven down below its
        lock_position then. Upward moves stay allowed. Positions are raw
        (HA scale); inverted covers are mirrored here.
        """
        blocked_logged = self._runtime_set("_move_blocked_logged")
        if not self._is_sensor_unknown(cover_raw, "lock_sensor"):
            blocked_logged.discard(entity_id)
            return False
        if cover_raw.get("inverted", False):
            target, current = 100 - raw_target, 100 - raw_current
        else:
            target, current = raw_target, raw_current
        lock_pos = self._cover_val(cover_raw, "lock_position")
        if not isinstance(lock_pos, (int, float)) or isinstance(lock_pos, bool):
            lock_pos = 100
        if target < current and target < lock_pos:
            _LOGGER.debug(
                "[%s] Window state unknown: not lowering %d%% -> %d%% (lock position %d%%)",
                entity_id, current, target, lock_pos,
            )
            # Once per blocking episode: the apply cycle re-checks every scan
            if entity_id not in blocked_logged:
                blocked_logged.add(entity_id)
                sensor = cover_raw.get("lock_sensor")
                self._log(LOG_EVENT_STATUS, entity_id,
                          f"Move to {target}% blocked: window {sensor} state unknown",
                          {"key": "move_blocked_window_unknown", "sensor": sensor,
                           "position": target})
            return True
        blocked_logged.discard(entity_id)
        return False

    def _keep_status_sensor_unknown(self, entity_id: str, cover_raw: dict[str, Any]) -> None:
        """Keep LOCKED/VENTING while a lock/vent sensor is unavailable (log once)."""
        status = self._cover_states.get(entity_id, CoverStatus.AUTO)
        if entity_id in self._sensor_unknown_kept:
            _LOGGER.debug("[%s] Lock/vent sensor unavailable, keeping %s", entity_id, status.value)
            return
        self._sensor_unknown_kept.add(entity_id)
        sensors = ", ".join(
            s for s in (cover_raw.get("lock_sensor"), cover_raw.get("vent_sensor")) if s
        )
        current = self._get_current_position(entity_id)
        _LOGGER.debug(
            "[%s] Sensor %s unavailable: keeping %s (kept at %s%%)",
            entity_id, sensors, status.value, current,
        )
        self._log(LOG_EVENT_STATUS, entity_id, f"{status.value} kept (sensor unavailable)",
                  {"key": "sensor_unavailable", "status": status.value,
                   "sensor": sensors, "position": current})
