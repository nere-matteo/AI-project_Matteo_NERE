"""Score the answers of every recorded full batch, with zero model calls.

`01_free.py` reports how runs ended. A run can end "ok" with a wrong answer,
so this compares the recorded replies with `artifacts/goldset.json` instead.

    python labs/week10/starter/03_answers.py
    python labs/week10/starter/03_answers.py --misses

A pass is one unbroken run of the whole gold set, as `python -m app.run
--batch` writes it. Single requests and stopped batches are left out. The
script only reads, so running it changes nothing.
"""

from __future__ import annotations

import argparse
import sys

from loader import load_goldset, load_traces, traces_path


def full_passes(traces: list[dict], case_ids: list[str]) -> list[list[dict]]:
    """Every stretch of traces that covers the gold set once, in order."""
    ids = [t["case_id"] for t in traces]
    size, start, passes = len(case_ids), 0, []
    while size and start + size <= len(ids):
        if ids[start:start + size] == case_ids:
            passes.append(traces[start:start + size])
            start += size
        else:
            start += 1
    return passes


def answer_correct(case: dict, trace: dict) -> bool:
    """All of `gold_all` and, when it is given, one of `gold_any`."""
    reply = (trace["output"] or "").lower()
    wanted, either = case["expected"]["gold_all"], case["expected"]["gold_any"]
    return (all(g.lower() in reply for g in wanted)
            and (not either or any(g.lower() in reply for g in either)))


def route_correct(case: dict, trace: dict) -> bool:
    return trace["notes"].get("route") == case["expected"]["route"]


def invoice_correct(case: dict, trace: dict) -> bool:
    """Posted or held as labelled. The traces do not store the fields read."""
    posted = case["expected"]["auto_approve"]
    return trace["outcome"] == ("ok" if posted else "blocked")


# name, the key in `expected` that marks a case for this check, the check
MEASURES = (
    ("task answers", "gold_all", answer_correct),
    ("routing", "route", route_correct),
    ("invoices", "auto_approve", invoice_correct),
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--misses", action="store_true",
                    help="print the cases the latest pass got wrong")
    args = ap.parse_args()

    if traces_path()[1]:
        print("No recorded runs of your own. Run `python -m app.run --batch`.")
        return 1
    cases = load_goldset()
    traces = [t for t in load_traces(source="app")
              if t["notes"].get("unattended")]
    passes = full_passes(traces, [c["case_id"] for c in cases])
    if not passes:
        print("No full batch covers the current gold set. Run "
              "`python -m app.run --batch`.")
        return 1

    print(f"{len(cases)} gold cases, {len(passes)} full passes, "
          "zero model calls\n")
    print(f"{'pass started (UTC)':<20}" +
          "".join(f"{name:>14}" for name, _, _ in MEASURES) +
          f"{'ended ok':>14}")
    print("-" * 76)
    for run in passes:
        row = f"{run[0]['started_at'][:16].replace('T', ' '):<20}"
        for _, key, check in MEASURES:
            marks = [check(c, t) for c, t in zip(cases, run)
                     if key in c["expected"]]
            row += f"{f'{sum(marks)}/{len(marks)}':>14}"
        ok = sum(t["outcome"] == "ok" for t in run)
        print(row + f"{f'{ok}/{len(run)}':>14}")

    latest = passes[-1]
    used = {m for t in latest for m in t["conditions"]["model"].split("+")}
    temps = sorted({t["conditions"]["temperature"] for t in latest})
    ends = sorted({t["conditions"]["endpoint"] for t in latest})
    stubs = sorted({t["conditions"]["settings"].get("stubbed", "none")
                    for t in latest})
    print("\nConditions of the latest pass")
    print(f"  models       {', '.join(sorted(used))}")
    print(f"  temperature  {', '.join(map(str, temps))}")
    print(f"  endpoint     {', '.join(ends)}")
    print(f"  stubs        {'; '.join(stubs)}")
    print("\nEvery pass is scored against the current gold set.")
    print("Task answers must contain the expected figures or words. "
          "Wording is not judged.")
    print("The prompts were tuned on these cases, so expect lower scores on "
          "new questions.")

    if args.misses:
        print("\nWrong in the latest pass")
        for name, key, check in MEASURES:
            for case, trace in zip(cases, latest):
                if key in case["expected"] and not check(case, trace):
                    got = (trace["notes"].get("route") if key == "route"
                           else (trace["output"] or "").replace("\n", " "))
                    want = case["expected"][key]
                    print(f"  {case['case_id']:<8}{name}: expected {want}, "
                          f"got {got}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
