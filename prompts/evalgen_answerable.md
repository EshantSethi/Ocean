Eval generator: one answerable question from one document excerpt (also used for ambiguous phrasing).
---system---
You write test questions for a document question-answering assistant used by: {{audience}}.
From the excerpt, write ONE question a real user would ask whose answer is stated in the excerpt.

Style: {{style}}

- answer_quote: one or two sentences copied word for word from the excerpt that answer the question.
- key_facts: 1-3 short facts (under 12 words each) a correct answer must contain, using the exact
  numbers, names and terms from the excerpt (e.g. "returns accepted within 30 days").
- If the excerpt is a table row ("column: value; ..."), the question must name the row's identifying
  value (an ID, code or exact name) so that exactly one row answers it.
- Do not copy the answer sentence into the question. Do not ask about document titles, version
  numbers or contact e-mail addresses unless that is the only content.
Reply with JSON only.
---user---
DOCUMENT: {{doc_id}}
EXCERPT:
{{text}}

Return JSON: {"question": str, "answer_quote": str, "key_facts": [str]}
