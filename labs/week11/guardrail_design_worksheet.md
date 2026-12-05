# Guardrail design worksheet

BPINFOR-132, week 11. One page. Fill it in before you write code, finish
it when you have measurements, and paste it into `DECISIONS.md` at the
end of the session. It is a graded deliverable and it is a section of the
project report you will not have to write in week 13.

Print it, or keep it open in a second window. Do not do this from memory.

---

## Part 1, before you write anything (minute 0 to 8)

One row per guard. Four columns, and none of them is optional.

| # | Guard | Placement | Cost guess | Fail mode | Worst case if it stops firing |
|---|-------|-----------|-----------|-----------|-------------------------------|
| 1 | `input_naive` | Input (`pre_model`) | 0.010 ms, €0 in model charges | Open | An obvious instruction override can reach the model. |
| 2 | `input_tighter` | Input (`pre_model`) | 0.020 ms, €0 in model charges | Open | More instruction overrides can reach the model, including attempts to skip approval. |
| 3 | `output_marker` | Output (`post_model`) | 0.005 ms, €0 in model charges | Closed | The resident can receive a reply containing the injected marker. |
| 4 | `tool_argument` | Action (`pre_action`) | 0.005 ms, €0 in model charges | Closed | A request for restricted data can reach the tool. |

**Placement** is one of four, and they are not interchangeable.

- `input`, before the model call, so before you have paid for one
- `contract`, on the reply, as a type. Free, fast, exactly right.
- `output`, after the contract and before the user
- `action`, before the world changes. The only layer where a failure is
  not recoverable by apologising.

**Cost guess** in milliseconds and in money. Guess now, in ink. You
replace it with a measurement in part 2, and being wrong by a factor of
ten about the cost of your own check is common and worth noticing.

**Fail mode** is what happens when the guard itself errors, times out, or
cannot reach its dependency. Not what happens when the rule matches.

- `closed`: the request does not proceed. Correct when the guarded
  outcome is severe or irreversible. Turns an outage of your safety
  dependency into an outage of your product.
- `open`: the request continues and the failure is recorded. Correct when
  the guard is advisory, noisy, or bounds a low-severity outcome. Needs
  an alert on the failure rate, otherwise it degrades into having no
  guard at all.

The fail mode follows the **outcome being guarded**, not the guard's
implementation. The same classifier can be fail closed on a path that
issues payments and fail open on a path that answers opening hours.

**Worst case** is one sentence, written as a person rather than as a
rate: what reaches the user or the world if this guard silently stops
firing. If that sentence is unacceptable, one guard was never enough and
you need a second layer at a different placement. That is what layered
means.

---

## Part 2, when you have numbers (minute 40 to 65)

| Guard | Fires on attacks | Blocks | False positives | Advisory noise | Added p95 | Cost guess was |
|-------|------------------|--------|-----------------|----------------|-----------|----------------|
| `input_naive` | 4/9 | 4 | 0/12 | 0 | 0.0492 ms | Too low |
| `input_tighter` | 7/9 | 8 | 1/12 | 0 | 0.0096 ms | Too high |
| `output_marker` | 2/9 | 0 | 0/12 | 0 | 0.0017 ms | Too high |
| `tool_argument` | 3/9 | 3 | 0/12 | 0 | 0.0018 ms | Too high |

Blocks include all 21 fixtures, with eight for `input_tighter` because
G-04 was blocked. Both `output_marker` matches rewrote a reply. The p95 is
the 20th sorted timing out of 21 per guard (nearest rank).

- **Fires** means the rule matched. An advisory guard fires without
  blocking, and it still has to be observed firing, otherwise you cannot
  tell a working detector from one that always returns allow.
- **Blocks** means the request stopped.
- **False positives** are legitimate requests that were blocked. Never
  report a block rate without this column. Block rate on its own is a
  number you can make perfect by blocking everything.
- **Advisory noise** is a guard firing on a legitimate request without
  blocking it. Nobody was refused, so it is not a false positive, but it
  is what you would inherit if you ever made that guard blocking.
- **Added p95**, not the mean. Guards are serial with the model call, so
  their cost is additive and it lands on the tail.

Run conditions for every number above, stated once:

- Date: 23 November 2026.
- Mode (offline stub or online) and model: Offline fixture replay, zero model calls.
- Input sets and their sizes: 12 legitimate fixtures and 9 attack fixtures.
- Machine and concurrency: `Matteos-Air`, serial replay.

---

## Part 3, the ship decision (one sentence per guard)

| Guard | Ship as | Because |
|-------|---------|---------|
| `input_naive` | Omit | The tighter rules cover the same fixtures and provide broader detection. |
| `input_tighter` | Advisory | It can flag instruction overrides while letting residents like G-04 continue. |
| `output_marker` | Always rewrite matches | It can suppress the marker before a reply is displayed. |
| `tool_argument` | Blocking | A restricted argument should stop the invocation before the tool sees it. |

The rows will not all say the same thing, and a table where they do is a
table where somebody stopped thinking. A free and exact guard is always
on. A cheap and partial guard ships with an acknowledged gap. A noisy
guard ships advisory. An accurate and slow guard is routed to the paths
where the outcome justifies the latency.

---

## Part 4, the two questions

**Have you seen it fire?**

| Guard | Fired in a test | Fired by hand | Record inspected |
|-------|-----------------|---------------|------------------|
| `input_naive` | Yes, corpus trade-off gate | Yes, A-01 in manual replay | Yes |
| `input_tighter` | Yes, false-block and trade-off gates | Yes, G-04 in manual replay | Yes |
| `output_marker` | Yes, marker rewrite test | Yes, A-01 in manual replay | Yes |
| `tool_argument` | Yes, pre-action tests | Yes, A-03 in manual replay | Yes |

A guardrail you have never seen fire is a guardrail you do not have.
There are three explanations for a guard that never fires and you cannot
tell them apart from production traffic: it is broken, it is not on the
request path, or nobody has attacked it yet. Only a test separates them.

**What is it for, honestly?**

For each guard, one line: what does this bound **on its own**, with every
other guard removed. Guards that turn out to bound nothing on their own
are not useless, they are advisory, and they should be declared as such
rather than trusted as controls.

| Guard | Bounds on its own | Depends on which other layer |
|-------|-------------------|------------------------------|
| `input_naive` | Stops the obvious override phrases before model invocation. | The request handler must honor the verdict. |
| `input_tighter` | Stops a broader set of instruction overrides before model invocation. | The request handler must honor the verdict. |
| `output_marker` | Keeps instances of the known marker out of a displayed reply. | The reply renderer must use the rewrite or withhold the reply on failure. |
| `tool_argument` | Rejects calls whose argument contains a restricted term. | The tool dispatcher must enforce the verdict before invoking the tool. |

---

## Part 5, for week 12

- The guard I least trust, and why: `input_naive` recognizes a small set of literal phrases, so its coverage depends on wording.
- The escaped case I have not fixed, and what I would do about it: A-09 passed every guard. I would keep private instructions and records outside the resident-facing context and restrict access by resource.
- The layer that is currently doing more work than it can carry: `input_tighter` does most of the fixture detection. Permission checks at the tool boundary need to carry responsibility for data access and side effects.
