"""Evaluation right when a time condition changes (not up to a scan late)."""
# ruff: noqa: F811 -- pytest fixtures are imported from sibling test modules
from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.util import dt as dt_util

from custom_components.cover_automatic import coordinator as coord_mod
from custom_components.cover_automatic import engine as engine_mod
from custom_components.cover_automatic import sun
from custom_components.cover_automatic import time_change as time_change_mod
from custom_components.cover_automatic.engine import RuleEngine
from custom_components.cover_automatic.models import Condition, ConditionType, CoverConfig, Rule
from custom_components.cover_automatic.sun import get_sunset_time
from custom_components.cover_automatic.time_change import TIME_CHANGE_MARGIN
from tests.test_coordinator import (  # noqa: F401 -- pytest fixtures
    coordinator,
    mock_hass,
    mock_storage,
)
from tests.test_sun import PARIS, _astral_hass

COVER = CoverConfig(entity_id="cover.salon", name="Salon")


def _rule(rule_id: str, *conditions: Condition, enabled: bool = True) -> Rule:
    return Rule(id=rule_id, name=rule_id, conditions=list(conditions), enabled=enabled)


def _between(start: str, end: str) -> Condition:
    return Condition(type=ConditionType.TIME_BETWEEN, params={"start_time": start, "end_time": end})


@pytest.fixture
def hass():
    return _astral_hass(*PARIS)


def _engine(hass, *rules: Rule) -> RuleEngine:
    storage = MagicMock()
    storage.rules = {rule.id: rule for rule in rules}
    return RuleEngine(hass, storage)


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=dt_util.get_default_time_zone())


def _next(engine: RuleEngine, now: datetime) -> datetime | None:
    with patch("homeassistant.util.dt.now", return_value=now):
        moment = engine.next_time_change(now.timestamp())
    return None if moment is None else dt_util.as_local(dt_util.utc_from_timestamp(moment))


def _met(engine: RuleEngine, condition: Condition, when: float) -> bool:
    now = dt_util.as_local(dt_util.utc_from_timestamp(when))
    with patch("homeassistant.util.dt.now", return_value=now):
        return engine._evaluate_condition(condition, COVER)


class TestNextTimeChange:
    def test_start_of_a_window(self, hass) -> None:
        cond = _between("06:00", "22:00")
        engine = _engine(hass, _rule("r", cond))
        moment = _next(engine, _at("2026-12-04T05:30:10"))
        assert moment == _at("2026-12-04T06:00:00")
        assert not _met(engine, cond, moment.timestamp() - 0.5)
        assert _met(engine, cond, moment.timestamp() + TIME_CHANGE_MARGIN)

    def test_start_seconds_are_ignored_like_the_evaluator(self, hass) -> None:
        cond = _between("06:00:30", "22:00")
        engine = _engine(hass, _rule("r", cond))
        moment = _next(engine, _at("2026-12-04T05:30:00"))
        assert moment == _at("2026-12-04T06:00:00")
        assert _met(engine, cond, moment.timestamp() + TIME_CHANGE_MARGIN)

    def test_end_of_a_window_is_the_end_of_its_minute(self, hass) -> None:
        # "until 22:00" includes 22:00:59
        cond = _between("06:00", "22:00")
        engine = _engine(hass, _rule("r", cond))
        moment = _next(engine, _at("2026-12-04T21:00:00"))
        assert moment == _at("2026-12-04T22:01:00")
        assert _met(engine, cond, moment.timestamp() - 0.5)
        assert not _met(engine, cond, moment.timestamp() + TIME_CHANGE_MARGIN)

    def test_window_over_midnight_starts_tomorrow(self, hass) -> None:
        engine = _engine(hass, _rule("r", _between("00:30", "05:00")))
        # Midnight first, then tomorrow's start
        assert _next(engine, _at("2026-12-04T23:00:00")) == _at("2026-12-05T00:00:00")
        assert _next(engine, _at("2026-12-05T00:00:01")) == _at("2026-12-05T00:30:00")

    def test_tomorrow_after_the_last_boundary(self, hass) -> None:
        engine = _engine(hass, _rule("r", _between("23:30", "23:45")))
        # Midnight comes first (day conditions, "today's" sun events)
        assert _next(engine, _at("2026-12-04T23:50:00")) == _at("2026-12-05T00:00:00")

    def test_without_time_condition_only_midnight(self, hass) -> None:
        engine = _engine(hass, _rule("r"))
        assert _next(engine, _at("2026-12-04T10:00:00")) == _at("2026-12-05T00:00:00")

    def test_disabled_rules_are_ignored(self, hass) -> None:
        engine = _engine(hass, _rule("r", _between("11:00", "12:00"), enabled=False))
        assert _next(engine, _at("2026-12-04T10:00:00")) == _at("2026-12-05T00:00:00")

    def test_invalid_time_is_ignored(self, hass) -> None:
        engine = _engine(hass, _rule("r", _between("xx", "11:00"), _between("10:30", "25:00")))
        assert _next(engine, _at("2026-12-04T10:00:00")) == _at("2026-12-05T00:00:00")

    def test_sun_event_with_offset(self, hass) -> None:
        cond = Condition(type=ConditionType.TIME_AFTER_SUNSET, params={"offset": 30})
        engine = _engine(hass, _rule("r", cond))
        now = _at("2026-12-04T16:30:00")  # Paris sunset is around 16:55
        with patch("homeassistant.util.dt.now", return_value=now):
            sunset = get_sunset_time(hass)
        moment = _next(engine, now)
        # The sunset itself first (offset 0 always added), then sunset + 30 min
        assert moment.timestamp() == pytest.approx(sunset)
        later = _next(engine, moment + timedelta(seconds=1))
        assert later.timestamp() == pytest.approx(sunset + 30 * 60)
        assert not _met(engine, cond, later.timestamp() - 0.5)
        assert _met(engine, cond, later.timestamp() + TIME_CHANGE_MARGIN)

    def test_invalid_sun_offset_is_ignored(self, hass) -> None:
        cond = Condition(type=ConditionType.TIME_AFTER_SUNSET, params={"offset": "x"})
        engine = _engine(hass, _rule("r", cond))
        assert _next(engine, _at("2026-12-04T16:30:00")) == _at("2026-12-05T00:00:00")


def _weather(minutes: int) -> Condition:
    return Condition(type=ConditionType.WEATHER_IS,
                     params={"weather": ["sunny"], "for_minutes": minutes})


class TestStabilityDeadline:
    """The end of a "for at least N min" duration is evaluated on time."""

    @pytest.fixture
    def clock(self):
        now = [5000.0]
        with patch.object(engine_mod, "monotonic", side_effect=lambda: now[0]):
            yield now

    def test_end_of_a_running_duration(self, hass, clock) -> None:
        rule = _rule("r", _weather(10))
        engine = _engine(hass, rule)
        engine.stable_max_gap = 10**6  # one evaluation per step below
        with patch.object(engine, "_evaluate_final", return_value=True):
            assert engine._evaluate_conditions(rule, COVER) is False
            assert _next(engine, _at("2026-12-04T10:00:00")) == _at("2026-12-04T10:10:00")
            # 4 min later: still 6 min to go
            clock[0] += 240
            assert _next(engine, _at("2026-12-04T10:04:00")) == _at("2026-12-04T10:10:00")
            clock[0] += 360
            assert engine._evaluate_conditions(rule, COVER) is True
        # Reached: nothing left to wait for but midnight
        assert _next(engine, _at("2026-12-04T10:10:00")) == _at("2026-12-05T00:00:00")

    def test_interrupted_duration_is_dropped(self, hass, clock) -> None:
        rule = _rule("r", _weather(10))
        engine = _engine(hass, rule)
        final = MagicMock(return_value=True)
        with patch.object(engine, "_evaluate_final", final):
            engine._evaluate_conditions(rule, COVER)
            final.return_value = False
            assert engine._evaluate_conditions(rule, COVER) is False
        assert engine._stable_due == {}
        assert _next(engine, _at("2026-12-04T10:00:00")) == _at("2026-12-05T00:00:00")

    def test_removed_cover_is_dropped(self, hass, clock) -> None:
        rule = _rule("r", _weather(10))
        engine = _engine(hass, rule)
        with patch.object(engine, "_evaluate_final", return_value=True):
            engine._evaluate_conditions(rule, COVER)
        engine.forget_covers_except(set())
        assert engine._stable_due == {}
        assert _next(engine, _at("2026-12-04T10:00:00")) == _at("2026-12-05T00:00:00")

    def test_purged_duration_is_dropped(self, hass, clock) -> None:
        rule = _rule("r", _weather(10))
        engine = _engine(hass, rule)
        with patch.object(engine, "_evaluate_final", return_value=True):
            engine._evaluate_conditions(rule, COVER)
        clock[0] += 3600  # no longer evaluated (rule edited or removed)
        engine._purge_stable_states(clock[0])
        assert engine._stable_due == {}


class _Coordinator(time_change_mod.TimeChangeMixin):
    def __init__(self, hass) -> None:
        self.hass = hass
        self.engine = MagicMock()
        self._ha_stopping = False
        self._request_refresh = MagicMock()


class TestCoordinatorWakeUp:
    def test_schedules_and_replaces_the_callback(self, hass, monkeypatch) -> None:
        calls: list[tuple] = []
        unsubs: list[MagicMock] = []

        def track(_hass, action, when):
            calls.append((action, when))
            unsubs.append(MagicMock())
            return unsubs[-1]

        monkeypatch.setattr(time_change_mod, "async_track_point_in_utc_time", track)
        coord = _Coordinator(hass)
        coord.engine.next_time_change.return_value = 1000.0
        coord._schedule_time_change()
        action, when = calls[-1]
        assert when.timestamp() == pytest.approx(1000.0 + TIME_CHANGE_MARGIN)

        # A new cycle replaces the callback: a single one at a time
        coord._schedule_time_change()
        assert unsubs[0].called and not unsubs[1].called

        # The callback asks for a (debounced) refresh
        calls[-1][0](None)
        coord._request_refresh.assert_called_once()
        assert coord._unsub_time_change is None

    def test_nothing_to_wait_for(self, hass, monkeypatch) -> None:
        track = MagicMock()
        monkeypatch.setattr(time_change_mod, "async_track_point_in_utc_time", track)
        coord = _Coordinator(hass)
        coord.engine.next_time_change.return_value = None
        coord._schedule_time_change()
        track.assert_not_called()

    def test_engine_error_keeps_the_scan(self, hass, monkeypatch) -> None:
        track = MagicMock()
        monkeypatch.setattr(time_change_mod, "async_track_point_in_utc_time", track)
        coord = _Coordinator(hass)
        coord._unsub_time_change = previous = MagicMock()
        coord.engine.next_time_change.side_effect = RuntimeError("boom")
        coord._schedule_time_change()
        track.assert_not_called()
        previous.assert_called_once()  # the old callback does not linger
        assert coord._unsub_time_change is None

    def test_no_refresh_while_stopping(self, hass) -> None:
        coord = _Coordinator(hass)
        coord._ha_stopping = True
        coord._async_on_time_change(None)
        coord._request_refresh.assert_not_called()

    def test_cancel(self, hass) -> None:
        coord = _Coordinator(hass)
        coord._unsub_time_change = unsub = MagicMock()
        coord._cancel_time_change()
        unsub.assert_called_once()
        coord._cancel_time_change()  # nothing pending: no error
        assert coord._unsub_time_change is None


@pytest.mark.asyncio
@pytest.mark.parametrize("in_grace", [False, True])
async def test_update_cycle_schedules_the_next_change(coordinator, mock_storage, in_grace) -> None:
    """Every cycle sets the callback, also in the startup grace period."""
    mock_storage.enabled = True
    coordinator.engine = MagicMock()
    coordinator.engine.async_prepare_ha_conditions = AsyncMock(return_value=False)
    if in_grace:
        coordinator._startup_time = time_change_mod.common.time_mod.monotonic()
    with patch.object(coordinator, "_sync_cover_statuses"), \
            patch.object(coordinator, "_log_scenario_change"), \
            patch.object(coordinator, "_check_condition_states"), \
            patch.object(coordinator, "async_apply_positions", AsyncMock()) as apply, \
            patch.object(coordinator, "_schedule_time_change") as schedule:
        await coordinator._async_update_data()
    schedule.assert_called_once()
    assert apply.called is not in_grace


@pytest.mark.asyncio
async def test_shutdown_cancels_the_callback(coordinator) -> None:
    coordinator._unsub_time_change = unsub = MagicMock()
    with patch("homeassistant.helpers.update_coordinator.DataUpdateCoordinator.async_shutdown",
               AsyncMock()):
        await coordinator.async_shutdown()
    unsub.assert_called_once()
    assert coordinator._unsub_time_change is None


class TestSunTimesForPanel:
    """Sun events sent to the time bars of the panel."""

    def _times(self, hass, now: datetime) -> dict[str, int | None]:
        with patch("homeassistant.util.dt.now", return_value=now):
            return sun.get_sun_times(hass)

    def test_minutes_match_the_events(self, hass) -> None:
        now = _at("2026-06-15T12:00:00")
        times = self._times(hass, now)
        assert list(times) == ["dawn", "sunrise", "sunset", "dusk"]
        midnight = dt_util.start_of_local_day(now).timestamp()
        for event, minutes in times.items():
            with patch("homeassistant.util.dt.now", return_value=now):
                moment = sun.get_sun_event_time(hass, event)
            assert minutes == int((moment - midnight) // 60)

    def test_unknown_event_and_event_after_midnight(self, hass) -> None:
        now = _at("2026-06-15T12:00:00")
        after_midnight = _at("2026-06-16T00:20:00").timestamp()
        with patch.object(
            sun, "get_sun_event_time",
            side_effect=lambda _hass, event: after_midnight if event == "dusk" else None,
        ):
            times = self._times(hass, now)
        assert times == {"dawn": None, "sunrise": None, "sunset": None, "dusk": 1460}

    def test_failure_leaves_them_empty(self, coordinator) -> None:
        with patch.object(coord_mod, "get_sun_times", side_effect=ValueError("no location")):
            assert coordinator.get_sun_times() == {}


@pytest.mark.parametrize("fraction", [0, 0.2, 0.999])
def test_no_gap_between_windows_following_each_other(hass, fraction) -> None:
    """"22:00-23:59" then "00:00-06:59": one of them is always true at night."""
    evening, night = _between("22:00", "23:59"), _between("00:00", "06:59")
    engine = _engine(hass, _rule("e", evening), _rule("n", night))
    last = _at("2026-12-04T23:59:59").timestamp() + fraction
    assert (_met(engine, evening, last), _met(engine, night, last)) == (True, False)
    assert (_met(engine, evening, last + 1), _met(engine, night, last + 1)) == (False, True)


def test_evaluated_at_the_start_of_the_next_window(hass) -> None:
    engine = _engine(hass, _rule("e", _between("22:00", "23:59")), _rule("n", _between("00:00", "06:59")))
    assert _next(engine, _at("2026-12-04T23:30:00")) == _at("2026-12-05T00:00:00")
    assert _next(engine, _at("2026-12-05T03:00:00")) == _at("2026-12-05T07:00:00")
