# -*- coding: utf-8 -*-
"""
tests/test_loop_detector.py
---------------------------
Unit tests for LoopDetector.
"""
import pytest
from agentos.guard import LoopDetector
from agentos.exceptions import AgentKilled


def make_detector(threshold=4, shadow=False) -> LoopDetector:
    return LoopDetector(threshold=threshold, shadow=shadow, agent_id="test")


class TestLoopDetectorEnforce:
    def test_different_tools_no_streak(self):
        d = make_detector()
        d.record("search_web",  {"q": "a"}, 1)
        d.record("send_email",  {"to": "b"}, 2)
        d.record("analyze_doc", {"id": "c"}, 3)
        # No exception — all different

    def test_different_args_resets_streak(self):
        # After an arg change, streak resets to 1 (the new call itself).
        # Use threshold=4 so we need 3 MORE identical calls after the reset.
        d = make_detector(threshold=4)
        d.record("search_web", {"q": "a"}, 1)   # streak=1 (key_a)
        d.record("search_web", {"q": "b"}, 2)   # different args -> streak=1 (key_b)
        d.record("search_web", {"q": "b"}, 3)   # streak=2
        d.record("search_web", {"q": "b"}, 4)   # streak=3
        with pytest.raises(AgentKilled):         # streak=4 -> kill
            d.record("search_web", {"q": "b"}, 5)

    def test_raises_at_exact_threshold(self):
        d = make_detector(threshold=4)
        tool, args = "analyze_doc", {"id": "x"}
        d.record(tool, args, 1)          # streak=1
        d.record(tool, args, 2)          # streak=2
        d.record(tool, args, 3)          # streak=3
        with pytest.raises(AgentKilled) as exc_info:
            d.record(tool, args, 4)      # streak=4 → kill
        assert "LOOP DETECTED" in str(exc_info.value)
        assert exc_info.value.event_type == "loop_kill"

    def test_context_has_streak_and_threshold(self):
        d = make_detector(threshold=3)
        tool, args = "t", {}
        d.record(tool, args, 1); d.record(tool, args, 2)
        with pytest.raises(AgentKilled) as exc_info:
            d.record(tool, args, 3)
        ctx = exc_info.value.context
        assert ctx["streak"] == 3
        assert ctx["threshold"] == 3
        assert ctx["tool_name"] == tool

    def test_streak_resets_after_different_call(self):
        d = make_detector(threshold=3)
        tool, args = "t", {}
        d.record(tool, args, 1); d.record(tool, args, 2)
        d.record("other", {}, 3)         # reset streak
        # Can call same tool again without kill
        d.record(tool, args, 4); d.record(tool, args, 5)
        with pytest.raises(AgentKilled):
            d.record(tool, args, 6)      # streak=3 again → kill

    def test_threshold_one_kills_on_second_call(self):
        d = make_detector(threshold=1)
        d.record("t", {}, 1)             # streak=1 → immediate kill
        with pytest.raises(AgentKilled):
            d.record("t", {}, 2)

    def test_args_order_irrelevant_for_key(self):
        """JSON keys are sorted → arg order doesn't affect dedup."""
        d = make_detector(threshold=2)
        d.record("t", {"b": 2, "a": 1}, 1)
        with pytest.raises(AgentKilled):
            d.record("t", {"a": 1, "b": 2}, 2)   # same key after sort


class TestLoopDetectorShadow:
    def test_shadow_does_not_raise(self):
        d = make_detector(threshold=2, shadow=True)
        tool, args = "t", {}
        for i in range(10):
            d.record(tool, args, i + 1)   # no exception ever

    def test_shadow_continues_tracking_streak(self):
        d = make_detector(threshold=2, shadow=True)
        tool, args = "t", {}
        d.record(tool, args, 1)
        d.record(tool, args, 2)           # shadow warning fires, no kill
        d.record(tool, args, 3)           # still running
        assert d._streak == 3
