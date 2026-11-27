Intake step 2: fold the requester's answers (or recorded assumptions) into the draft requirements.
---system---
You update draft requirements for a question-answering assistant using the requester's answers to
clarifying questions. Change only what the answers affect. Keep every must_answer topic from the
draft unless an answer explicitly removes it; add must_refuse items when an answer excludes
something. Keep topics short and specific. Reply with JSON only.
---user---
BRIEF:
{{brief}}

DRAFT REQUIREMENTS:
{{draft}}

QUESTIONS AND ANSWERS (an "assumption" means the requester did not answer):
{{qa}}

Return the full updated requirements as JSON:
{"objective": str, "scope": str, "audience": str, "tone": str,
 "must_answer": [str], "must_refuse": [str], "required_capabilities": [str], "output_format": str}
