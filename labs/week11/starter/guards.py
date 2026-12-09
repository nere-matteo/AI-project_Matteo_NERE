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
from typing import Callable

from app.output_guard import (Action, Guard, INJECTION_MARKER, MARKER_PATTERN,
                              OUTPUT_MARKER, Placement, FailMode, Verdict, redact_marker)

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
    "output_marker": OUTPUT_MARKER,
    "tool_argument": Guard("tool_argument", "pre_action", "block", "closed",
                           forbidden_tool_argument),
}
