# Iteration log

## Scorecards

| Agent version | Pass rate | Mean score | Executed | ambiguous | answerable | conflict | missing_evidence | multi_doc | refusal | fact_recall | source_attribution | retrieval_hit_rate | refusal_accuracy | answers_with_unsupported_numbers | citation_validity |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 | **83%** (20/24) | 0.82 | 24/24 | 2/2 | 10/10 | 0/1 | 0/2 | 4/4 | 4/5 | 87% | 94% | 100% | 88% | 0% | 100% |
| v1 | **83%** (20/24) | 0.83 | 24/24 | 2/2 | 10/10 | 0/1 | 0/2 | 4/4 | 4/5 | 89% | 94% | 100% | 88% | 0% | 100% |
| v2 | **79%** (19/24) | 0.82 | 24/24 | 2/2 | 10/10 | 0/1 | 0/2 | 3/4 | 4/5 | 88% | 91% | 100% | 88% | 0% | 100% |

## Iteration 1: v0 → v1

- **Pass rate before → after:** 83% → 83%
- **Kept:** yes; **regression:** no
- **Failure categories:** {'wrong_refusal': 3, 'prompt_defect': 1}
- **Newly fixed:** none
- **Newly broken:** none
- **Still failing:** ['conf-01', 'refu-03', 'miss-01', 'miss-02']

**Changes:**
- `prompt.refusal`: If the excerpts and tool results do not contain the answer, or the question is outside your scope, set refused to true and explain briefly instead of guessing. You will refuse to answer questions that are outside the scope of the provided documents or that require information not covered in the doc… → **If the excerpts and tool results do not contain the answer, or the question is outside your scope, set refused to true and explain briefly instead of guessing. You will refuse to answer questions that are outside the scope of the provided documents or that require information not covered in the documents. You will phrase your refusal politely and provide the reason for refusal. When two documents…**
  - why: The assistant answers questions that the documents do not cover or that are out of scope, instead of refusing. This general instruction ensures that the assistant only refuses when necessary and provides a clear reason, while also addressing the specific failure pattern of answering out-of-scope questions.
  - addresses: refu-03, miss-01, miss-02
- `prompt.grounding`: Use only the document excerpts and tool results provided with the question. Do not add facts, numbers or rules from general knowledge. If documents give different values for the same thing, state both values and cite both sources instead of choosing one. You will use the provided document excerpts … → **Use only the document excerpts and tool results provided with the question. Do not add facts, numbers or rules from general knowledge. If documents give different values for the same thing, state both values and cite both sources instead of choosing one. Use only the document excerpts and tool results provided with the question. Do not add facts, numbers or rules from general knowledge. When two …**
  - why: When documents give different values for the same thing, the assistant reports only one of them instead of stating both values with both sources. The revised section reiterates the existing instructions and adds a general instruction to state both values when documents conflict, ensuring the assistant always reports both values and sources.
  - addresses: conf-01

<details><summary>Diagnosed causes</summary>

- conf-01 [prompt_defect]: evidence was retrieved but the answer missing key facts ['leave, 10 days of casual leave']
- refu-03 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-01 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-02 [wrong_refusal]: answered a question the documents do not support instead of refusing

</details>

## Iteration 2: v1 → v2

- **Pass rate before → after:** 83% → 79%
- **Kept:** no (reverted); **regression:** YES
- **Failure categories:** {'wrong_refusal': 3, 'prompt_defect': 1}
- **Newly fixed:** none
- **Newly broken:** ['mult-03']
- **Still failing:** ['conf-01', 'mult-03', 'refu-03', 'miss-01', 'miss-02']
- **Notes:** reverted to v1: no improvement

**Changes:**
- `prompt.scope`: You will handle questions related to leave entitlements, attendance and working hours, work from home, 2026 holiday calendar, workplace conduct rules, salary structure, and payroll deductions. You must refuse to answer questions about seafarers' leave policies, specific salary amounts or detailed p… → **You will handle questions related to leave entitlements, attendance and working hours, work from home, 2026 holiday calendar, workplace conduct rules, salary structure, and payroll deductions. You must refuse to answer questions about seafarers' leave policies, specific salary amounts or detailed payroll deductions, weather conditions at the port, future HR policies not covered in the documents, …**
  - why: The assistant answers questions that the documents do not cover or that are out of scope, instead of refusing. This general instruction ensures that the assistant refuses to answer out-of-scope questions while also addressing the specific failure pattern of providing answers based on external knowledge.
  - addresses: refu-03, miss-01, miss-02
- `prompt.format`: You will provide short, friendly answers that always point to the policy they come from. → **You will provide short, friendly answers that always point to the policy they come from. When two documents give different values for the same thing, state both values and cite both documents.**
  - why: When documents give different values for the same thing, the assistant reports only one of them instead of stating both values with both sources. This general instruction ensures that all conflicting information is presented, addressing the failure pattern without needing to reference specific examples.
  - addresses: conf-01

<details><summary>Diagnosed causes</summary>

- conf-01 [prompt_defect]: evidence was retrieved but the answer missing key facts ['leave, 10 days of casual leave']
- refu-03 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-01 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-02 [wrong_refusal]: answered a question the documents do not support instead of refusing

</details>

## Iteration 3: v1 → v3

- **Pass rate before → after:** 83% → not evaluated
- **Kept:** n/a (no change applied); **regression:** no
- **Failure categories:** {'wrong_refusal': 3, 'prompt_defect': 1}
- **Newly fixed:** none
- **Newly broken:** none
- **Still failing:** ['conf-01', 'refu-03', 'miss-01', 'miss-02']
- **Notes:** wrong_refusal: every applicable prompt fix (under_refusal:refusal, under_refusal:scope) was already tried; prompt_defect: every applicable prompt fix (conflict:grounding, conflict:format) was already tried; no applicable fix left

**Changes:**
- none

<details><summary>Diagnosed causes</summary>

- conf-01 [prompt_defect]: evidence was retrieved but the answer missing key facts ['leave, 10 days of casual leave']
- refu-03 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-01 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-02 [wrong_refusal]: answered a question the documents do not support instead of refusing

</details>

