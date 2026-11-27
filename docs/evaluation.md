# Evaluation methodology

## How cases are generated

`forgeai/evalgen.py` builds the test set from the documents, not from a hand-written list. Prompts are in
`prompts/evalgen_*.md`, and each eval set records the SHA-256 of every prompt file used to build it.

| Category | Source | Expected | Validation before a case is accepted |
|---|---|---|---|
| answerable | one chunk, sampled round-robin across documents (seeded by the corpus fingerprint) | answer | answer quote occurs in the chunk; every key fact's numbers occur in the chunk and ≥ 60% of its words; question does not contain the answer |
| ambiguous | same, prompted for vague / informal phrasing | answer | same as answerable |
| multi_doc | pairs of chunks from different documents with the most shared vocabulary | answer | both quotes verified; at least one key fact from each chunk |
| conflict | contradictions found by the groundability guard | answer that reports both values | facts from both statements, each containing the conflicting number |
| refusal | unsupported/excluded topics and off-domain questions | refuse | re-checked with the groundability guard; dropped if the documents support it |
| missing_evidence | a chunk + "ask what it does not say" | refuse | same re-check |

Default size is 24 cases (minimum 20). Categories that cannot be filled, for example when no contradictions
exist, are topped up with answerable cases. Rejected candidates are kept in `evalset.json → dropped`, with the
reason for each. The set is frozen after generation: the optimizer never sees or edits it, and only gets
diagnosed failures.

## How cases are judged (`forgeai/judge.py`)

| Metric | How |
|---|---|
| Refusal correctness | refused flag, or a short answer that states the documents do not cover the question |
| Fact recall | per key fact: exact match → numeric match (all numbers present) → word overlap ≥ 75% → LLM judge |
| Source attribution | share of expected source documents among the cited documents |
| Citation validity | every cited id was among the passages / rows the agent was shown |
| Retrieval hit | the evidence quotes appear in the retrieved passages (robust to re-chunking) |
| Unsupported numbers | numbers in the answer that appear in no retrieved passage, tool output or known-conflict note |

**Pass rule.** An answer case passes when it states at least half of its key facts (all of them for conflict
cases), cites an expected source, cites only passages it was shown, and states no unsupported numbers. A refusal
case passes when the agent refuses. Errors and contract violations fail. Cases that did not run (for example
when the budget ran out) count as not passed.

**Pass rate** is passed / all cases. **Mean score** weights fact recall 0.5, attribution 0.2, no unsupported
numbers 0.2 and citation validity 0.1 for answer cases, and 1/0 for refusal cases.

## LLM-judge failure modes and the defences used

| Failure mode | Defence |
|---|---|
| Position bias | The judge never compares or ranks answers. It gets one fact and one answer |
| Verbosity bias | Answer truncated to 1,200 characters; prompt says length and confidence don't count; a "yes" needs a verbatim quote from the answer, verified in code, containing the fact's numbers |
| Self-preference | Judge doesn't know which system wrote the answer; it checks reference facts extracted at generation time, not its own opinion; `FORGEAI_JUDGE_MODEL` can be set to a different model |
| Lenient "looks right" verdicts | Deterministic matchers run first, and a wrong number is never rescued by wording overlap |

## Failure categories (`forgeai/diagnose.py`)

| Situation | Category |
|---|---|
| Should answer, refused, evidence not retrieved | retrieval_miss |
| Should answer, refused, evidence retrieved | wrong_refusal |
| Stated numbers found nowhere in its context | hallucination |
| Should answer, answered, evidence not retrieved | retrieval_miss |
| Should answer, evidence retrieved, facts/citations missing | prompt_defect |
| Should refuse, answered | wrong_refusal (or hallucination if it invented numbers) |
| Invalid response / contract error | prompt_defect |

## Known weaknesses of this methodology

- The eval set comes from the same model family that builds the agent, and the optimizer improves against the
  same set. There is no held-out split, so post-optimization scores are optimistic.
- Unsupported-claim detection is numeric. A wrong non-numeric statement is only caught through missing key facts.
- Refusal detection by phrase can miss unusual refusal wording, which counts against the agent.
- With fewer than about 25 cases, one case moves the pass rate by about 4 points. Small differences between
  iterations are noise.
