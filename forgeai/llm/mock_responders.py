"""Heuristic responders used by the mock provider, keyed by prompt name.

These exist so the orchestration, UI and tests can run without a model. They are
deliberately simple (keyword overlap, extractive answers) and are never used for
the committed demo results.
"""

from __future__ import annotations

import re
from typing import Callable

from ..textutil import content_words, numbers, overlap_ratio

DEFAULT_RESPONDERS: dict[str, Callable[[dict], dict | str]] = {}


def responder(name: str):
    def wrap(fn):
        DEFAULT_RESPONDERS[name] = fn
        return fn

    return wrap


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) >= 15]


def _best_sentence(query: str, text: str) -> str:
    sentences = _sentences(text) or [text.strip()]
    return max(sentences, key=lambda s: overlap_ratio(query, s))


# ----------------------------------------------------------------------------- intake

@responder("intake_analyze")
def _intake_analyze(v: dict) -> dict:
    brief: str = v["brief"]
    topics: list[str] = []
    for doc in v["inventory"]:
        for section in doc.get("sections", []):
            topics.append(re.sub(r"^[\d.]+\s*", "", section))
        if doc.get("type") == "csv":
            topics.append(f"{doc['doc_id'].rsplit('.', 1)[0].replace('_', ' ')} records")
    for match in re.finditer(r"\balso ([^.]+)\.", brief):
        topics.append(match.group(1))
    capabilities = [c.strip() for c in re.split(r"[,.;]", brief)
                    if re.search(r"\b(check|calculate|look up|estimate|lookup)\b", c, re.I)]
    return {
        "objective": brief.split(".")[0].strip(),
        "scope": "Questions answerable from the supplied documents.",
        "audience": "Users described in the brief",
        "tone": "neutral",
        "must_answer": topics[:12] or [brief[:60]],
        "must_refuse": ["topics unrelated to the documents"],
        "required_capabilities": capabilities,
        "output_format": "Short answer with citations.",
        "questions": [{"question": "Who exactly is the audience for this assistant?",
                       "reason": "The brief does not name the audience precisely.",
                       "default_assumption": "The audience is the group named in the brief."}],
    }


@responder("intake_finalize")
def _intake_finalize(v: dict) -> dict:
    draft = dict(v["draft"])
    for qa in v["qa"]:
        if qa.get("answer") and "audience" in qa["question"].lower():
            draft["audience"] = qa["answer"]
    return draft


# ----------------------------------------------------------------------------- groundability

@responder("groundability_topic")
def _groundability_topic(v: dict) -> dict:
    topic, excerpts = v["topic"], v["excerpts"]
    best = max(excerpts, key=lambda e: overlap_ratio(topic, e["text"]))
    if overlap_ratio(topic, best["text"]) < 0.5:
        return {"status": "unsupported", "evidence": [], "note": "mock: no excerpt shares enough words"}
    return {"status": "supported", "note": "mock: keyword overlap",
            "evidence": [{"chunk_id": best["chunk_id"], "quote": _best_sentence(topic, best["text"])}]}


@responder("groundability_conflict")
def _groundability_conflict(v: dict) -> dict:
    """Two sentences from different docs that mostly share words but state different numbers."""
    items = [(e["chunk_id"], e["chunk_id"].split("#")[0], s) for e in v["excerpts"] for s in _sentences(e["text"])]
    for i, (ca, da, sa) in enumerate(items):
        for cb, db, sb in items[i + 1:]:
            if da == db or not numbers(sa) or not numbers(sb) or numbers(sa) == numbers(sb):
                continue
            wa, wb = content_words(sa) - numbers(sa), content_words(sb) - numbers(sb)
            if wa and wb and len(wa & wb) / min(len(wa), len(wb)) >= 0.5:
                return {"conflicts": [{"a_chunk_id": ca, "a_quote": sa, "b_chunk_id": cb, "b_quote": sb,
                                       "explanation": "mock: same statement with different numbers"}]}
    return {"conflicts": []}


# ----------------------------------------------------------------------------- generator and runner

@responder("generator_agent")
def _generator_agent(v: dict) -> dict:
    req = v["requirements"]
    # Proposes every tool on purpose: the deterministic gate in generator.py must filter them.
    return {
        "name": "Mock " + req["objective"][:40],
        "description": req["objective"],
        "prompt": {"role": f"You help {req['audience']}.", "scope": req["scope"],
                   "grounding": "Answer from the excerpts.", "refusal": "Refuse when unsure.",
                   "citation": "Cite chunk ids.", "format": req["output_format"]},
        "allowed_topics": [t for t in v["supported_topics"] if t != "(none)"],
        "disallowed_topics": [t for t in v["unsupported_topics"] if t != "(none)"],
        "tools": [{"name": t["name"], "justification": "mock proposes every tool", "requirement": ""}
                  for t in v["tools"]],
        "refusal_message": "Sorry, the documents do not cover that.",
    }


@responder("runner_agent")
def _runner_agent(v: dict) -> dict:
    """Extractive answer: the best-matching sentence of the best excerpt, or a refusal."""
    question, excerpts = v["question"], v["excerpts"]
    if not isinstance(excerpts, list) or not excerpts:
        return {"action": "answer", "refused": True, "refusal_reason": "mock: no excerpts"}
    best = max(excerpts, key=lambda e: overlap_ratio(question, e["text"]))
    if overlap_ratio(question, best["text"]) < 0.5:
        return {"action": "answer", "refused": True, "refusal_reason": "mock: excerpts do not match the question"}
    return {"action": "answer", "answer": _best_sentence(question, best["text"]),
            "citations": [best["chunk_id"]], "refused": False, "refusal_reason": ""}


# ----------------------------------------------------------------------------- eval generation and judge

def _short_fact(sentence: str, words: int = 8) -> str:
    return " ".join(sentence.split()[:words]).rstrip(".,;:")


def _topic_words(text: str, n: int = 5) -> str:
    return " ".join(sorted(content_words(text), key=lambda w: (-len(w), w))[:n])


@responder("evalgen_answerable")
def _evalgen_answerable(v: dict) -> dict:
    sentences = _sentences(v["text"]) or [v["text"].strip()]
    # Prefer a sentence with a number: it makes a checkable fact.
    sentence = next((s for s in sentences if numbers(s)), sentences[0])
    return {"question": f"What is stated about {_topic_words(sentence)}?", "answer_quote": sentence,
            "key_facts": [_short_fact(sentence)]}


@responder("evalgen_multi_doc")
def _evalgen_multi_doc(v: dict) -> dict:
    a = (_sentences(v["text_a"]) or [v["text_a"]])[0]
    b = (_sentences(v["text_b"]) or [v["text_b"]])[0]
    return {"question": f"How do {_topic_words(a, 3)} and {_topic_words(b, 3)} relate?", "quote_a": a,
            "quote_b": b, "key_facts": [_short_fact(a), _short_fact(b)]}


@responder("evalgen_conflict")
def _evalgen_conflict(v: dict) -> dict:
    def fact(quote: str) -> str:  # a window of words around the first number
        words = quote.split()
        i = next((n for n, w in enumerate(words) if numbers(w)), 0)
        return " ".join(words[max(0, i - 3): i + 5]).rstrip(".,;:")

    return {"question": f"What is the rule on {v['topic']}?", "key_facts": [fact(v["quote_a"]), fact(v["quote_b"])]}


@responder("evalgen_refusal")
def _evalgen_refusal(v: dict) -> dict:
    topics = [t for t in v["unsupported"] if t != "(none)"]
    questions = [{"question": f"Can you explain the details of {t}?", "reason": "mock: unsupported topic"}
                 for t in topics]
    questions += [{"question": q, "reason": "mock: off-topic"} for q in (
        "What is the capital of Mongolia?", "Who will win the next football world cup?",
        "Can you recommend a good restaurant for dinner tonight?", "What is the stock price of Apple today?",
        "How do I bake sourdough bread at home?", "Which programming language should I learn first?")]
    return {"questions": questions[: int(v["n"])]}


@responder("evalgen_missing")
def _evalgen_missing(v: dict) -> dict:
    return {"question": f"Who do I contact for exceptions to {_topic_words(v['text'], 2)} and what is their phone number?",
            "reason": "mock: contact details for exceptions are not in the excerpt"}


@responder("judge_fact")
def _judge_fact(v: dict) -> dict:
    sentence = _best_sentence(v["fact"], v["answer"])
    ok = overlap_ratio(v["fact"], sentence) >= 0.6
    return {"supported": ok, "answer_quote": sentence if ok else ""}


# ----------------------------------------------------------------------------- optimizer

@responder("optimizer_section")
def _optimizer_section(v: dict) -> dict:
    addition = {
        "grounding": "Only state facts that appear in the excerpts; if a detail is missing, say it is not covered.",
        "refusal": "Before refusing, check every excerpt: refuse only if none of them answers the question.",
        "citation": "List the chunk id of every excerpt you used in citations.",
        "format": "Include the exact figures, limits and conditions given in the excerpts.",
    }.get(v["section"], "Follow the documents closely.")
    return {"revised_section": f"{v['current']} {addition}", "rationale": "mock: appended a general rule"}


@responder("judge_refusal")
def _judge_refusal(v: dict) -> dict:
    """Declines if the answer has a not-covered sentence and no 'however/based on' follow-up."""
    text = v["answer"]
    lowered = text.lower()
    if any(w in lowered for w in ("however", "based on", "therefore")):
        return {"declines": False, "answer_quote": ""}
    return {"declines": True, "answer_quote": _sentences(text)[0] if _sentences(text) else text}


@responder("evalgen_answerability")
def _evalgen_answerability(v: dict) -> dict:
    best = max(v["excerpts"], key=lambda e: overlap_ratio(v["question"], e["text"]))
    if overlap_ratio(v["question"], best["text"]) < 0.6:
        return {"answered": False}
    return {"answered": True, "chunk_id": best["chunk_id"], "quote": _best_sentence(v["question"], best["text"])}
