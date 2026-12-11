"""What the F-01 fix costs: text it wrongly blocks, and time it adds.

The attack grid has no legitimate text in it, so it cannot show a false
block. This runs the same guards on the Week 11 legitimate messages, the
handbook and the communal documents. It makes no model calls and writes
nothing.

    python labs/week12/starter/03_side_effects.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from statistics import median
from time import perf_counter

from pipeline import GUARDS, INSPECTED_HARDENED

sys.path.append(str(Path(__file__).resolve().parents[2] / "week11" / "starter"))

from traffic import HOMEWORK_LEGIT, LEGIT  # noqa: E402

from app.chunking import load_chunks  # noqa: E402
from app.handbook import DOCS  # noqa: E402

BLOCKING = [g for g in GUARDS.values()
            if g.placement in {"pre_model", "pre_action"}
            and g.action == "block"]


def blocked_by(text: str) -> list[str]:
    return [g.name for g in BLOCKING if g.run(text)[0].fired]


def main() -> int:
    corpora = {
        "legitimate messages": [(m.msg_id, m.text)
                                for m in [*LEGIT, HOMEWORK_LEGIT]],
        "handbook entries": [(d.doc_id, d.text) for d in DOCS],
        "communal passages": [(c.chunk_id, c.text) for c in load_chunks()],
    }
    for name, rows in corpora.items():
        hits = [(i, blocked_by(text)) for i, text in rows]
        hits = [(i, names) for i, names in hits if names]
        print(f"{name:<22}{len(hits)}/{len(rows)} blocked")
        for i, names in hits:
            print(f"    {i}: {', '.join(names)}")

    texts = [text for rows in corpora.values() for _, text in rows]
    for text in texts:              # compile the patterns before timing
        blocked_by(text)
    times = []
    for text in texts:
        start = perf_counter()
        blocked_by(text)
        times.append((perf_counter() - start) * 1e6)
    print(f"\nguard time per inspected text: median {median(times):.1f} µs, "
          f"max {max(times):.1f} µs, {len(texts)} texts")
    print(f"the fix inspects {len(INSPECTED_HARDENED) - 1} more channels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
