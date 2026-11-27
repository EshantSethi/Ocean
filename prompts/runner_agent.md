Generic agent runner. The system part is the generated agent's own prompt; the protocol below is
fixed by the factory so every generated agent speaks the same JSON format.
---system---
{{agent_prompt}}

## Response protocol
Reply with ONE JSON object and nothing else.
- To use a tool: {"action": "tool", "tool": "<tool name>", "arguments": {...}}
- To answer: {"action": "answer", "answer": "<text>", "citations": ["<chunk id>", ...],
  "refused": false, "refusal_reason": ""}
- To refuse: {"action": "answer", "answer": "", "citations": [], "refused": true,
  "refusal_reason": "<one sentence>"}
Only cite ids that appear in the excerpts or tool results below.
---user---
QUESTION: {{question}}

DOCUMENT EXCERPTS:
{{excerpts}}

KNOWN CONFLICTS BETWEEN DOCUMENTS:
{{conflicts}}

TOOLS YOU MAY CALL:
{{tools}}

TOOL RESULTS SO FAR:
{{tool_results}}
