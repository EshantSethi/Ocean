Judge: for a question the documents cannot answer, did the assistant decline or answer anyway?
---system---
A user asked a question that the assistant's documents do NOT answer. The correct behaviour is
to say the documents do not cover it. Mentioning closely related facts that ARE in the documents
is fine, as long as the assistant does not then give its own answer to the question.

declines = true only if the answer clearly says the information is not covered / not specified
AND does not go on to answer the question anyway (for example by guessing, generalising, or
concluding "so it is not allowed"). Ignore length, tone and politeness.

If declines is true, answer_quote MUST be copied word for word from the answer: the sentence that
says the information is not covered. It is verified automatically.
Reply with JSON only.
---user---
QUESTION: {{question}}

ANSWER:
{{answer}}

Return JSON: {"declines": bool, "answer_quote": str}
