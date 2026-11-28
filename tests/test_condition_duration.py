"""Stability duration of the integration's own conditions ("Depuis au moins (min)")."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.cover_automatic import engine as engine_mod
from custom_components.cover_automatic.engine import RuleEngine
from custom_components.cover_automatic.models import (
    Condition,
    ConditionType,
    CoverConfig,
    Rule,
)

COVER = CoverConfig(entity_id="cover.salon", name="Salon")


def _cond(minutes=10, ctype=ConditionType.WEATHER_IS, negate=False):
    return Condition(type=ctype, params={"weather": ["sunny"], "for_minutes": minutes}, negate=negate)


def _rule(*conds):
    return Rule(id="r1", name="R", conditions=list(conds))


@pytest.fixture
def engine():
    eng = RuleEngine(MagicMock(), MagicMock())
    eng.stable_max_gap = 10**6  # one evaluation per step below
    return eng


@pytest.fixture
def clock():
    now = [1000.0]
    with patch.object(engine_mod, "monotonic", side_effect=lambda: now[0]):
        yield now


class TestModel:
    def test_zero_not_stored(self) -> None:
        cond = Condition.from_dict({"type": "weather_is", "params": {"for_minutes": 0}})
        assert "for_minutes" not in cond.to_dict()["params"]
        assert cond.for_minutes == 0

    def test_kept_and_clamped(self) -> None:
        assert Condition.from_dict({"type": "sun_on_facade", "params": {"for_minutes": "5"}}).for_minutes == 5
        assert Condition.from_dict({"type": "sun_on_facade", "params": {"for_minutes": 99999}}).for_minutes == 1440
        assert Condition.from_dict({"type": "sun_on_facade", "params": {"for_minutes": -3}}).for_minutes == 0
        assert Condition.from_dict({"type": "sun_on_facade", "params": {"for_minutes": "x"}}).for_minutes == 0

    def test_time_conditions_have_none(self) -> None:
        cond = Condition.from_dict({"type": "time_between", "params": {"for_minutes": 5}})
        assert "for_minutes" not in cond.params and cond.for_minutes == 0

    def test_round_trip(self) -> None:
        cond = Condition.from_dict({"type": "room_occupied", "params": {"for_minutes": 7}})
        assert Condition.from_dict(cond.to_dict()).for_minutes == 7


class TestEngine:
    def test_counts_only_after_the_duration(self, engine, clock) -> None:
        rule = _rule(_cond(10))
        with patch.object(engine, "_evaluate_final", return_value=True):
            assert engine._evaluate_conditions(rule, COVER) is False
            clock[0] += 9 * 60
            assert engine._evaluate_conditions(rule, COVER) is False
            clock[0] += 60
            assert engine._evaluate_conditions(rule, COVER) is True

    def test_stops_at_once_and_restarts(self, engine, clock) -> None:
        rule = _rule(_cond(5))
        final = MagicMock(return_value=True)
        with patch.object(engine, "_evaluate_final", final):
            engine._evaluate_conditions(rule, COVER)
            clock[0] += 300
            assert engine._evaluate_conditions(rule, COVER) is True
            final.return_value = False
            assert engine._evaluate_conditions(rule, COVER) is False
            final.return_value = True
            clock[0] += 60
            assert engine._evaluate_conditions(rule, COVER) is False

    def test_without_duration_immediate(self, engine, clock) -> None:
        with patch.object(engine, "_evaluate_final", return_value=True):
            assert engine._evaluate_conditions(_rule(_cond(0)), COVER) is True
        assert engine._stable_since == {}

    def test_not_applies_to_the_inverted_result(self, engine, clock) -> None:
        rule = _rule(_cond(5, negate=True))
        # weather is NOT sunny (False before NOT) -> met, after 5 min only
        with patch.object(engine, "_evaluate_tristate", return_value=False):
            assert engine._evaluate_conditions(rule, COVER) is False
            clock[0] += 300
            assert engine._evaluate_conditions(rule, COVER) is True

    def test_editing_the_condition_restarts(self, engine, clock) -> None:
        cond = _cond(5)
        rule = _rule(cond)
        with patch.object(engine, "_evaluate_final", return_value=True):
            engine._evaluate_conditions(rule, COVER)
            clock[0] += 300
            cond.params["weather"] = ["cloudy"]
            assert engine._evaluate_conditions(rule, COVER) is False

    def test_per_cover(self, engine, clock) -> None:
        rule = _rule(_cond(5))
        other = CoverConfig(entity_id="cover.bureau", name="Bureau")
        with patch.object(engine, "_evaluate_final", return_value=True):
            engine._evaluate_conditions(rule, COVER)
            clock[0] += 300
            assert engine._evaluate_conditions(rule, other) is False
            assert engine._evaluate_conditions(rule, COVER) is True

    def test_forgotten_cover_and_stale_timers(self, engine, clock) -> None:
        rule = _rule(_cond(5))
        with patch.object(engine, "_evaluate_final", return_value=True):
            engine._evaluate_conditions(rule, COVER)
        engine.forget_covers_except(set())
        assert engine._stable_since == {}
        engine._stable_purged_at = clock[0]
        engine.stable_max_gap = 180.0
        with patch.object(engine, "_evaluate_final", return_value=True):
            engine._evaluate_conditions(rule, COVER)
            clock[0] += 1200
            engine._evaluate_conditions(_rule(_cond(5, ctype=ConditionType.ROOM_OCCUPIED)), COVER)
        assert len(engine._stable_since) == 1


def test_rounded() -> None:
    assert Condition.from_dict({"type": "weather_is", "params": {"for_minutes": 2.6}}).for_minutes == 3
    assert "for_minutes" not in Condition.from_dict({"type": "weather_is", "params": {"for_minutes": 0.2}}).params


def test_restarts_after_a_gap_in_evaluation(engine, clock) -> None:
    """Rule left out a while (other scenario, disabled): the duration restarts."""
    engine.stable_max_gap = 180.0
    rule = _rule(_cond(5))
    with patch.object(engine, "_evaluate_final", return_value=True):
        engine._evaluate_conditions(rule, COVER)
        clock[0] += 120
        engine._evaluate_conditions(rule, COVER)
        clock[0] += 240  # not evaluated for 4 min (> 3 min)
        assert engine._evaluate_conditions(rule, COVER) is False
        clock[0] += 300
        assert engine._evaluate_conditions(rule, COVER) is False  # 5 min without check again
        for _ in range(5):
            clock[0] += 60
            met = engine._evaluate_conditions(rule, COVER)
        assert met is True
