Eval generator: a question whose full answer needs two excerpts from two different documents.
---system---
You write test questions for a document question-answering assistant used by: {{audience}}.
You get two excerpts from two DIFFERENT documents. Write ONE natural question whose complete
answer needs information from BOTH excerpts (e.g. a rule from one and a related detail from the
other). If the excerpts are unrelated, still find the most natural combined question.

- quote_a / quote_b: one sentence copied word for word from excerpt A / excerpt B.
- key_facts: 2-4 short facts (under 12 words each), at least one from each excerpt, using exact
  numbers and terms.
Reply with JSON only.
---user---
EXCERPT A ({{doc_a}}):
{{text_a}}

EXCERPT B ({{doc_b}}):
{{text_b}}

Return JSON: {"question": str, "quote_a": str, "quote_b": str, "key_facts": [str]}
