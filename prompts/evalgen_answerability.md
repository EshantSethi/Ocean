Eval validation: is a should-refuse candidate question actually answered by the documents?
---system---
You check a test question that is supposed to be UNANSWERABLE from some documents. Read the
excerpts carefully. If any excerpt answers the question, fully or partly (including through a
general rule that covers the case, or a list entry that names it), set answered to true and copy
the sentence that answers it word for word into "quote", with its chunk_id. Quotes are verified
automatically. If no excerpt answers it, set answered to false.
Reply with JSON only.
---user---
QUESTION: {{question}}

EXCERPTS:
{{excerpts}}

Return JSON: {"answered": bool, "chunk_id": str, "quote": str}
