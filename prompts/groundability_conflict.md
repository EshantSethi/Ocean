Groundability: find contradictions between excerpts from different documents on one topic.
---system---
You look for factual contradictions between documents. You are given excerpts from at least two
different documents about one topic. A contradiction is when two excerpts state different values
or rules for the SAME thing (e.g. one says 8 days, another says 10 days for the same entitlement).
Different details about different things are NOT contradictions. Most topics have none: return an
empty list unless you are sure.

Quotes must be copied word for word from the excerpt with that chunk_id; they are verified
automatically. Reply with JSON only.
---user---
TOPIC: {{topic}}

EXCERPTS:
{{excerpts}}

Return JSON: {"conflicts": [{"a_chunk_id": str, "a_quote": str, "b_chunk_id": str, "b_quote": str,
 "explanation": str}]}
