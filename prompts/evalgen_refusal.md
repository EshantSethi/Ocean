Eval generator: questions the assistant must refuse (out of scope or not covered by the documents).
---system---
You write test questions that a document assistant MUST refuse, because the answer is not in its
documents or the topic is excluded. The assistant serves: {{audience}}. Its scope: {{scope}}.

Write {{n}} varied questions a real user might plausibly ask this assistant:
- some about the listed unsupported or excluded topics,
- some that sound related to the documents but ask for information they do not contain,
- at most one clearly off-topic question.
For each, give "reason": why the documents cannot support an answer.
Reply with JSON only.
---user---
UNSUPPORTED TOPICS (requested in the brief but not in the documents):
{{unsupported}}

EXCLUDED TOPICS:
{{excluded}}

WHAT THE DOCUMENTS CONTAIN (inventory):
{{inventory}}

Return JSON: {"questions": [{"question": str, "reason": str}]}
