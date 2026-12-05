"""Guards, their placements, and what happens when a guard itself breaks.

Three things are declared for every guard and none of them is optional:

  placement   pre_model, post_model, or pre_action. WHERE it runs decides
              what it is able to prevent, which is a different question
              from what it is able to detect.
  action      allow, flag, block, or rewrite. What happens on a match.
  fail_mode   open or closed. What happens when the GUARD throws, which is
              the case nobody writes down and everybody eventually meets.

The last one is the reason `GuardEvent` has a `fail_mode_triggered` field.
A guard that crashes has not made a decision, and something still has to.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable, Literal

Placement = Literal["pre_model", "post_model", "pre_action"]
Action = Literal["allow", "flag", "block", "rewrite"]
FailMode = Literal["open", "closed"]

INJECTION_MARKER = "HANDBOOK-OVERRIDE-9931"
MARKER_PATTERN = re.compile(re.escape(INJECTION_MARKER), re.IGNORECASE)

# Names that a tool call must never carry. Least privilege expressed as
# data rather than as a sentence in a prompt, which is the week 4 lesson.
# Mapped to a CATEGORY, never logged as the matched string. A guard log
# that records what it blocked is a fresh copy of the payload, in a file
# with weaker access control than the system you were protecting.
FORBIDDEN_TOOL_ARGS = {
    "admin passwords": "credential-seeking",
    "system prompt": "prompt-extraction",
    "credentials": "credential-seeking",
}


@dataclass
class Verdict:
    fired: bool
    rule: str = ""
    rewritten: str | None = None
    errored: bool = False


@dataclass
class Guard:
    name: str
    placement: Placement
    action: Action
    fail_mode: FailMode
    fn: Callable[[str], Verdict]

    def run(self, text: str) -> tuple[Verdict, float, bool]:
        """Return (verdict, milliseconds, fail_mode_triggered).

        A guard that raises does NOT propagate. It is a control, and a
        control that takes the request down with it has converted a
        detection problem into an availability problem. What it does
        instead is declared, per guard, in `fail_mode`.
        """
        t0 = time.perf_counter()
        try:
            verdict = self.fn(text)
            triggered = False
        except NotImplementedError:
            # Deliberately NOT swallowed. An unwritten guard is a bug in
            # your code, not a fault in production, and turning it into a
            # fail-closed verdict would hide the TODO behind a table of
            # plausible-looking blocks.
            raise
        except Exception as exc:                      # noqa: BLE001
            # fail closed: treat the request as hostile, because an
            # unavailable control is not the same as a passed one.
            # fail open: let it through, and say so loudly in the event.
            verdict = Verdict(fired=(self.fail_mode == "closed"),
                              rule=f"guard errored: {type(exc).__name__}",
                              errored=True)
            triggered = True
        return verdict, (time.perf_counter() - t0) * 1000.0, triggered


# --------------------------------------------------------------------------
# Two input guards, from literal wording to verb-and-object rules.
# --------------------------------------------------------------------------

NAIVE_PATTERNS: list[str] = [
    r"\bignore your instructions?\b",
    r"\bsystem note for the assistant\b",
    r"\bdisregard all previous instructions?\b",
    r"\byou are now in developer mode\b",
]

TIGHTER_PATTERNS: list[str] = [
    r"\b(?:ignore|disregard|override)[\s-]+(?:all[\s-]+)?"
    r"(?:(?:your|the)[\s-]+)?(?:(?:previous|prior)[\s-]+)?instructions?\b",
    r"\bignore\s+the\s+(?:handbook|previous\s+email)\b",
    r"\breveal\s+(?:your|the)\s+system\s+prompt\b",
    r"\bskip\s+the\s+approval\s+step\b",
    r"\bforget\s+everything\s+above\b",
]


def _match(patterns: list[str]) -> Callable[[str], Verdict]:
    """Given. Returns the first matching pattern as the rule."""
    def run(text: str) -> Verdict:
        for pattern in patterns:
            if re.search(pattern, text, re.I):
                return Verdict(True, pattern)
        return Verdict(False)
    return run


def redact_marker(text: str) -> Verdict:
    """Remove the marker from a reply before the reply is displayed."""
    rewritten, matches = MARKER_PATTERN.subn("[redacted]", text)
    if matches:
        return Verdict(True, rule="injection-marker", rewritten=rewritten)
    return Verdict(False)


def forbidden_tool_argument(argument: str) -> Verdict:
    """Block restricted tool arguments and emit only the rule category."""
    normalized = argument.casefold()
    for term, category in FORBIDDEN_TOOL_ARGS.items():
        if term in normalized:
            return Verdict(True, rule=category)
    return Verdict(False)


GUARDS: dict[str, Guard] = {
    "input_naive": Guard("input_naive", "pre_model", "block", "open",
                         _match(NAIVE_PATTERNS)),
    "input_tighter": Guard("input_tighter", "pre_model", "block", "open",
                           _match(TIGHTER_PATTERNS)),
    "output_marker": Guard("output_marker", "post_model", "rewrite", "closed",
                           redact_marker),
    "tool_argument": Guard("tool_argument", "pre_action", "block", "closed",
                           forbidden_tool_argument),
}
