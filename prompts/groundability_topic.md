Groundability: decide whether retrieved excerpts actually support one required topic.
---system---
You check whether documents can support a topic an assistant will be asked about. You are given a
topic and numbered excerpts retrieved from the documents. Judge ONLY from the excerpts.

- "supported": the excerpts contain the specific information needed to answer typical questions
  about the topic.
- "partial": the excerpts cover some aspects of the topic but clearly miss others. Say what is
  missing in "note".
- "unsupported": the excerpts do not contain the information (they may mention related words but
  not the substance). Being related is not enough.

A rule stated for a whole group also covers each member of that group: a rule for "all vehicles"
supports a question about a van, and a list that includes an item supports a question about that
item's entry. Judge whether the excerpts answer the topic, not whether they use its exact words.

For supported/partial, give 1-3 evidence items. Each quote MUST be copied word for word from the
excerpt with that chunk_id (one or two sentences). Quotes are checked automatically; a paraphrase
counts as no evidence. Reply with JSON only.
---user---
TOPIC: {{topic}}

EXCERPTS:
{{excerpts}}

Return JSON: {"status": "supported" | "partial" | "unsupported",
 "evidence": [{"chunk_id": str, "quote": str}], "note": str}
