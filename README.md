# Remerbaach help desk

A help-desk assistant for the fictional commune of Remerbaach, built for BPINFOR-132. It runs on local models through Ollama.

It can:

- answer questions from the communal handbook and documents
- turn a message into a service request and hold it until a person approves it
- read an invoice image, check its amounts, and either report it as posted or hold it for review

The reasons behind the design, with the measurements, are in [DECISIONS.md](DECISIONS.md). The security assessment is in [labs/week12/red_team_report.md](labs/week12/red_team_report.md).

## Setup

You need Python 3.10 or later and [Ollama](https://ollama.com). The project was last tested with Python 3.14 and Ollama 0.40.21 on a MacBook Air M3 with 16 GB of memory.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

`pip install -e .` is enough to run the application. `[dev]` adds the packages for the tests, the Week 5 agents and the Week 10 judge.

## Ollama models

Start Ollama, then download the four models (about 11 GB):

```bash
ollama pull qwen3:4b-instruct
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
ollama pull qwen3-vl:4b
```

| Model | Used for |
| --- | --- |
| `qwen3:4b-instruct` | Routing, extracting requests, short replies, and the Week 10 judge |
| `qwen2.5:7b` | Answering questions with tools |
| `nomic-embed-text` | Searching the documents and stored facts |
| `qwen3-vl:4b` | Reading invoice images |

The recorded results use a context length of 4,096 tokens. A full-size phone photo of an invoice does not fit in that, so reduce it to about 40% first.

## Run

Run every command from the repository root with the environment active.

```bash
# Ask a question
python -m app.run "When is the bin collected in sector A?"

# Make a request. It asks for approval and is held after 30 seconds without an answer.
python -m app.run "The badge reader at the main entrance is broken."

# Process an invoice
python -m app.run --image labs/week09/images/INV-002.png "Process this invoice."

# Skip the router and choose the route
python -m app.run --route status "What is the status of my ticket?"

# See which parts are built
python -m app.run --stages
```

At the approval prompt, type `approve`, `reject`, or an edit such as `edit {"urgency": "urgent"}`.

Each run prints its steps, the answer, the latency, the tokens, and an estimate of what it would cost on a hosted model. The estimate uses the course price list of 10 August 2026. The run is also saved in `artifacts/traces.jsonl`, and the output guard's decision in `artifacts/guard_events.jsonl`.

The first request is slower because the models have to load. Most questions then take 10 to 30 seconds, and an invoice takes over a minute.

## Scoring

Run the whole gold set twice, without anyone approving requests:

```bash
python -m app.run --batch --repeat 2
```

This took about 45 minutes. Use nothing else on Ollama meanwhile, because slow calls can time out and change the results.

Then score the saved runs. This makes no model calls:

```bash
python labs/week10/starter/03_answers.py
python labs/week10/starter/03_answers.py --misses   # also list the wrong answers
```

| Score | Cases | Counts as correct when |
| --- | ---: | --- |
| Task answers | 10 | The reply contains the expected figures or words |
| Routing | 24 | The message goes to the labelled route |
| Invoices | 5 | The invoice is posted or held as labelled |
| Ended ok | 63 | The run finished normally, whether or not the answer is right |

Results on 10 December 2026, with local models at temperature 0:

| Pass | Task answers | Routing | Invoices | Ended ok |
| --- | ---: | ---: | ---: | ---: |
| First | 9/10 | 21/24 | 5/5 | 51/63 |
| Second | 8/10 | 21/24 | 5/5 | 50/63 |

The prompts were tuned on these same cases, so new questions would probably score lower.

Other measurements:

| Command | What it reports |
| --- | --- |
| `python labs/week10/starter/01_free.py` | Consistency, robustness, predictability and safety, from the saved runs. Rewrites `artifacts/week10_free.json`. |
| `python labs/week10/starter/02_judge.py --replay` | How often the model judge agrees with 12 human labels, from saved scores. Leave out `--replay` to score again. |
| `python labs/week12/starter/01_surface.py --hardened` | Which attacks get past the guards |
| `python labs/week12/starter/03_side_effects.py` | Which legitimate texts the guards block |

## Tests

```bash
python -m pytest -q labs/week10/starter -m "not judged"
python -m pytest -q labs/week11/starter
python -m pytest -q labs/week12/starter
python -m project.verify
```

`project.verify` checks that the saved artifacts match the course contracts.

## Known limits

- Some urgent reports are treated as questions, so no request is prepared. REQ-04 is an example.
- A question that needs a calculation can exceed the 60-second limit.
- Changes typed while approving an invoice are ignored.
- The Week 11 input and tool guards run in the lab replay. The application itself uses only the output guard.
- Nothing is sent to a real ticket system or ledger.

## Folders

| Folder | Contents |
| --- | --- |
| `app/` | The application |
| `project/` | Course code for traces, contracts, models and prices |
| `corpus/` | Communal documents used for retrieval |
| `artifacts/` | Saved runs, the gold set and results |
| `labs/` | Weekly exercises, tests and findings |
| `project_spine/` | The original course copy of `project/` |
