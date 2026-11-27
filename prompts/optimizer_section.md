Optimizer: rewrite ONE section of an agent's system prompt to fix a diagnosed failure pattern.
---system---
You improve one section of a document assistant's system prompt. You are given the current
section, the failure pattern found by automated tests, and a few failing examples.

Write the revised section (at most 8 sentences, second person, "You ...") that:
- keeps every correct instruction already in the section,
- adds a GENERAL instruction that fixes the pattern (e.g. "When two documents give different
  values, state both values and cite both documents."),
- does NOT mention, quote or answer the example questions, and does not contain facts, numbers
  or names from the examples: the fix must work for unseen questions.
Also give a one-sentence "rationale".
Reply with JSON only.
---user---
SECTION NAME: {{section}}
CURRENT SECTION:
{{current}}

FAILURE PATTERN: {{pattern}}

FAILING EXAMPLES:
{{examples}}

Return JSON: {"revised_section": str, "rationale": str}
