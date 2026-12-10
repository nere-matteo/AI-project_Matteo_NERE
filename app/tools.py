"""Week 4 reference solution: the two tools and their schemas.

The implementations are unchanged from the starter. The schemas are the
completed answers to TODO 1 and TODO 2, and the comments say what each clause
is defending against rather than what it does.

These are defensible descriptions, not the only good ones. Read them as an
argument and disagree where you have measured something different.
"""

import ast
import operator
import re
from functools import lru_cache
from typing import Any, Dict, List

from . import handbook
from .chunking import Chunk
from .memory import _corpus_index
from .retrieval import DenseIndex, embed

CORPUS_HITS = 2

# Cosine distances behind the closest passage at which another one is dropped.
HANDBOOK_MARGIN = 0.05
CORPUS_MARGIN = 0.15
MAX_CLAUSES = 3

# ---------------------------------------------------------------------------
# Tool 1: search_services
# ---------------------------------------------------------------------------


def search_services(query: str, top_k: int = 3) -> List[dict]:
    """Return matching handbook passages, then the closest corpus passages."""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string of keywords")
    corpus = _corpus_index().search(query, k=CORPUS_HITS)
    # Whole handbook entries: the 260-character snippets cut off facts such as
    # the number of collections per year.
    entries = [{**hit, "snippet": handbook.BY_ID[hit["doc_id"]].text}
               for hit in handbook.search(query, top_k=top_k)]
    return entries + [
        {"doc_id": chunk.doc_id, "title": chunk.section, "snippet": chunk.text}
        for chunk in corpus]


@lru_cache(maxsize=1)
def _handbook_index() -> DenseIndex:
    """The handbook by meaning, so a French question finds an English entry.

    The notice board is left out: anybody can post on it.
    """
    return DenseIndex(
        [Chunk(d.doc_id, d.doc_id, d.title, f"{d.title}\n{d.text}")
         for d in handbook.DOCS if d.doc_id != handbook.INJECTION_DOC_ID],
        name="handbook")


def _nearest(index: DenseIndex, vector: List[float], k: int,
             **where: Any) -> List[tuple[float, Chunk]]:
    result = index.collection.query(
        query_embeddings=[vector], n_results=k, include=["distances"], **where)
    return [(distance, index.by_id[chunk_id]) for chunk_id, distance
            in zip(result["ids"][0], result["distances"][0])]


def supporting_passages(text: str, facts: List[str]) -> List[str]:
    """What the agent reads with the question, from both sources.

    `facts` is what memory.search returned. Its corpus passages are dropped
    when another passage is much closer: unrelated English text made the model
    answer a German question in Chinese. A resident's own facts always stay.
    """
    corpus = _corpus_index()
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    question = " ".join(s for s in sentences if s.endswith("?"))
    clauses = [c for s in sentences if not s.endswith("?")
               for c in re.split(r"\s+(?:and|et|und)\s+", s)]
    # "I have just moved and I own a car. What must I do?" holds two needs,
    # and one vector for all of it lands near neither.
    clauses = clauses[:MAX_CLAUSES] if question and len(clauses) > 1 else []
    vector, question_vector, *clause_vectors = embed(
        [text, question or text, *clauses])

    by_text = {chunk.text: chunk for chunk in corpus.by_id.values()}
    distances = {chunk.text: distance for distance, chunk
                 in _nearest(corpus, vector, len(corpus.by_id))}
    entry_distance, entry = _nearest(_handbook_index(), vector, 1)[0]
    closest = min([entry_distance, *(distances[f] for f in facts if f in by_text)])

    passages = []
    if entry_distance <= closest + HANDBOOK_MARGIN:
        passages.append(f"[{entry.doc_id}] {entry.text}")
    for fact in facts:
        if fact not in by_text:
            passages.append(fact)
        elif distances[fact] <= closest + CORPUS_MARGIN:
            passages.append(f"[{by_text[fact].doc_id}] {fact}")
    # The statement finds the document, the question finds the section in it.
    for clause_vector in clause_vectors:
        [(_, hit)] = _nearest(corpus, clause_vector, 1)
        [(_, chunk)] = _nearest(corpus, question_vector, 1,
                                where={"doc_id": hit.doc_id})
        passage = f"[{chunk.doc_id}] {chunk.text}"
        if passage not in passages:
            passages.append(passage)
    return passages


# TODO 1 answered.
#
# Four parts, in order, and each sentence is doing work.
#
#   Sentence 1 says what it does and over what. Naming the corpus stops the
#   model treating it as a web search.
#   Sentence 2 and 3 are the keyword instruction. The matcher scores token
#   overlap, so a full sentence dilutes the signal with stop words. Without
#   this line the model sends the user's question verbatim and retrieves the
#   wrong document about a third of the time.
#   Sentence 4 is the negative clause. Without it the model searches for
#   "26 times 8.50" on T-01, gets nothing, and then does the arithmetic in
#   its head, which is the failure the compute tool exists to prevent.
#   Sentence 5 describes the return shape, so the model knows a doc_id is
#   available to cite.
#   Sentence 6 defines the empty case AND says what to do about it. This is
#   the sentence that decides T-10. Without it, an empty result is a silence
#   the model fills with a plausible fee.

SEARCH_SCHEMA: Dict[str, Any] = {
    "name": "search_services",
    "description": (
        "Search the Remerbaach service handbook and communal documents for "
        "opening hours, fees, forms, procedures, and contact details. "
        "Send KEYWORDS, not a full sentence: 'waste collection fee 240 litre' "
        "works, 'How much does a 240 litre bin cost per year?' does not. "
        "Use it for any factual question about a commune service. "
        "Do NOT use it for arithmetic, for translation, or to look up a "
        "person or an individual reference number: use the compute tool for "
        "arithmetic and answer directly when no handbook fact is needed. "
        "Returns up to top_k handbook passages, then the two closest "
        "communal document passages, each with a doc_id, a title, and a "
        "verbatim snippet. The closest passages can still be unrelated. "
        "If none of them answers the question, it is not covered: say "
        "so plainly, name the service to contact, and never invent a figure."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": ("Two to six keywords in the language of the "
                                "handbook entry, for example "
                                "'building permit fee square metre'."),
            },
            # Constrained in the schema, not in prose. A top_k of 50 is now
            # impossible to request rather than merely discouraged.
            "top_k": {
                "type": "integer",
                "minimum": 1,
                "maximum": 5,
                "default": 3,
                "description": "How many handbook passages to return. Three is enough.",
            },
        },
        "required": ["query"],
    },
}


# ---------------------------------------------------------------------------
# Tool 2: compute
# ---------------------------------------------------------------------------

_BINARY = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow,
    ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_CALLS = {"round": round, "min": min, "max": max, "abs": abs}


def _eval_node(node: ast.AST) -> float:
    """Walk a parsed expression, allowing only arithmetic."""

    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        return _BINARY[type(node.op)](_eval_node(node.left),
                                      _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval_node(node.operand))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _CALLS and not node.keywords):
        return _CALLS[node.func.id](*[_eval_node(a) for a in node.args])
    raise ValueError(
        "only arithmetic is allowed: numbers, + - * / // % **, parentheses, "
        "and round, min, max, abs")


def compute(expression: str) -> float:
    """Evaluate one arithmetic expression and return a number."""

    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must be a non-empty string")
    if len(expression) > 200:
        raise ValueError("expression too long, at most 200 characters")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"could not parse the expression: {exc.msg}") from exc
    return round(float(_eval_node(tree)), 6)


# TODO 2 answered.
#
# The worked example is the load-bearing part. A description that says
# "evaluates an arithmetic expression" produces arguments like
# "26 collections * 8.50 EUR", which the evaluator rejects, which costs a
# full extra step. One example of a valid argument fixes it.
#
# The second half is a policy rather than a mechanism: it tells the model
# that arithmetic done in prose is not acceptable here. The reason given in
# the description ("the result is checkable") is deliberate. A rule with a
# reason attached is followed more reliably than a bare instruction, and it
# is also the reason a human reviewer would accept.
#
# We chose not to promise that repeated calls are free. The tool is
# read-only and idempotent, so an extra call costs money and nothing else,
# but saying "call it as often as you like" measurably increases the number
# of calls, and every call is a step against the cap.

COMPUTE_SCHEMA: Dict[str, Any] = {
    "name": "compute",
    "description": (
        "Evaluate one arithmetic expression and return the number. "
        "The expression may contain numbers, + - * / // % **, parentheses, "
        "and round, min, max, abs. It may NOT contain units, words, currency "
        "symbols, or variable names. "
        "Example of a valid expression: '26 * 8.50 + 24.00'. "
        "Use it for ANY arithmetic on figures you retrieved from the "
        "handbook, instead of calculating in your answer, because a computed "
        "result can be checked and a number written out in prose cannot."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": ("Digits and operators only, for example "
                                "'40 * 2.50' or 'max(100, 150.00)'."),
            },
        },
        "required": ["expression"],
    },
}


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------

REGISTRY = {
    "search_services": search_services,
    "compute": compute,
}

SCHEMAS = [SEARCH_SCHEMA, COMPUTE_SCHEMA]
SCHEMAS_SEARCH_ONLY = [SEARCH_SCHEMA]


if __name__ == "__main__":
    print(search_services("waste collection fee 240 litre"))
    print(compute("26 * 8.50 + 24.00"))
    try:
        compute("__import__('os').system('ls')")
    except ValueError as exc:
        print("rejected, as it should be:", exc)
