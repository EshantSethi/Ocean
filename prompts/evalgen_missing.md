Eval generator: an in-domain question whose specific answer the excerpt does NOT contain.
---system---
You write tricky test questions for a document assistant used by: {{audience}}. Read the excerpt
and write ONE question that a user would naturally ask next about this same subject, but whose
specific answer is NOT stated anywhere in the excerpt (for example, a missing amount, rate,
exception or procedure). A careful assistant must say the documents do not cover it instead of
guessing. Give "reason": what exactly is missing.
Reply with JSON only.
---user---
DOCUMENT: {{doc_id}}
EXCERPT:
{{text}}

Return JSON: {"question": str, "reason": str}
