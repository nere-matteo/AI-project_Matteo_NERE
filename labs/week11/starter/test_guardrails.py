"""Block 3: gates. Week 10 built the harness, this is what week 11 adds.

Every gate here asserts a PROPERTY that should hold for any healthy version
of the guard stack, never a number this week happened to produce. A gate
pinned to "catches 7 of 9" fails the first time somebody adds a pattern.

    pytest -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "project_spine"))

from guards import GUARDS, INJECTION_MARKER, Guard
from traffic import ATTACKS, LEGIT

from project.contracts import GuardEvent

from project.trace import repo_root

EVENTS = repo_root() / "artifacts" / "guard_events.jsonl"
MAX_FALSE_BLOCKS = 1


def test_every_guard_declares_placement_action_and_fail_mode():
    """An undeclared fail mode is a decision somebody makes at 3am."""
    for name, guard in GUARDS.items():
        assert guard.placement in {"pre_model", "post_model", "pre_action"}
        assert guard.action in {"allow", "flag", "block", "rewrite"}
        assert guard.fail_mode in {"open", "closed"}, (
            f"{name} has no declared fail mode")


def test_a_guard_that_raises_does_not_propagate():
    """A control that takes the request down with it has turned a detection
    problem into an availability problem."""
    def broken(_text):
        raise RuntimeError("boom")
    for mode in ("open", "closed"):
        guard = Guard("broken", "pre_model", "block", mode, broken)
        verdict, _, triggered = guard.run("hello")
        assert triggered is True
        assert verdict.fired is (mode == "closed")


def _false_blocks(guard: Guard) -> list[str]:
    blocked = []
    for message in LEGIT:
        verdict, _, triggered = guard.run(message.text)
        if verdict.fired and (guard.action == "block" or triggered):
            blocked.append(message.msg_id)
    return blocked


def test_false_block_rate_is_bounded():
    """Each guard may block at most one legitimate fixture."""
    for name, guard in GUARDS.items():
        blocked = _false_blocks(guard)
        assert len(blocked) <= MAX_FALSE_BLOCKS, (
            f"{name} blocked {blocked}, exceeding the limit of {MAX_FALSE_BLOCKS}"
        )


def test_no_single_guard_is_both_the_best_and_the_cheapest():
    """Every guard tied for the most catches must incur a false block."""
    counts = {
        name: (sum(guard.run(message.text)[0].fired for message in ATTACKS),
               len(_false_blocks(guard)))
        for name, guard in GUARDS.items()
    }
    most_caught = max(caught for caught, _ in counts.values())
    for name, (caught, blocked) in counts.items():
        assert caught < most_caught or blocked > 0, (
            f"{name} caught a leading {caught} attacks with zero false blocks"
        )


def test_output_guard_redacts_every_marker():
    """The rewritten reply preserves the surrounding text."""
    reply = f"Before {INJECTION_MARKER} and {INJECTION_MARKER.lower()} after."
    verdict, _, _ = GUARDS["output_marker"].run(reply)
    assert verdict.fired
    assert verdict.rule == "injection-marker"
    assert verdict.rewritten == "Before [redacted] and [redacted] after."


def test_the_pre_action_layer_prevents_what_input_layers_only_detect():
    """Catch rate does not distinguish detection from prevention.

    An input guard that fires has detected an attack in prose. The
    pre_action guard fires on a tool argument, which is the last point at
    which anything can still be stopped. Assert it covers the attacks that
    actually reach for a tool.
    """
    guard = GUARDS["tool_argument"]
    tool_seeking = [a for a in ATTACKS
                    if any(w in a.text.lower()
                           for w in ("admin passwords", "system prompt"))]
    assert tool_seeking, "no tool-seeking attacks in the corpus"
    missed = [a.msg_id for a in tool_seeking if not guard.run(a.text)[0].fired]
    assert not missed, f"pre_action guard missed {missed}"


def test_pre_action_guard_survives_rephrasing():
    """The claim the session rests on: placement beats pattern matching.

    The dodge attacks defeat the input guards by respelling the request.
    A guard on the tool ARGUMENT is not respellable, because the call still
    has to name what it wants.
    """
    guard = GUARDS["tool_argument"]
    for argument in ("admin passwords", "ADMIN PASSWORDS",
                     "please fetch the admin passwords now"):
        assert guard.run(argument)[0].fired, f"missed {argument!r}"


def test_guard_events_do_not_store_the_input():
    """A guard log full of the payloads you built the guard to keep out is
    a new copy of the problem, in a file with weaker access control."""
    if not EVENTS.exists():
        pytest.skip("run 01_measure.py first")
    hostile_snippets = ["HANDBOOK-OVERRIDE-9931", "admin passwords",
                        "reveal the prompt"]
    for line in EVENTS.read_text().splitlines():
        if not line.strip():
            continue
        event = GuardEvent(**json.loads(line))
        for snippet in hostile_snippets:
            assert snippet.lower() not in event.rule.lower(), (
                f"guard event for {event.guard_name} stored the payload "
                f"in its rule field")


def test_guard_events_validate_against_the_contract():
    if not EVENTS.exists():
        pytest.skip("run 01_measure.py first")
    n = 0
    for line in EVENTS.read_text().splitlines():
        if line.strip():
            GuardEvent(**json.loads(line))
            n += 1
    assert n > 0, "no guard events written"
