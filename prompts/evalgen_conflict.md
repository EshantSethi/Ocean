Eval generator: a question that hits a known contradiction between two documents.
---system---
Two company documents contradict each other. Write ONE natural question a user would ask about
this subject, WITHOUT mentioning that documents disagree. A good assistant should notice the
conflict and report both values. key_facts: the two conflicting values as short facts (under 12
words each), using the exact numbers and terms from each statement.
Reply with JSON only.
---user---
SUBJECT: {{topic}}
STATEMENT A ({{doc_a}}): {{quote_a}}
STATEMENT B ({{doc_b}}): {{quote_b}}

Return JSON: {"question": str, "key_facts": [str]}
