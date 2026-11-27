# Iteration log

## Scorecards

| Agent version | Pass rate | Mean score | Executed | ambiguous | answerable | conflict | missing_evidence | multi_doc | refusal | fact_recall | source_attribution | retrieval_hit_rate | refusal_accuracy | answers_with_unsupported_numbers | citation_validity |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v0 | **79%** (19/24) | 0.76 | 24/24 | 2/2 | 10/10 | 1/1 | 1/2 | 4/4 | 1/5 | 91% | 97% | 100% | 79% | 4% | 100% |
| v1 | **79%** (19/24) | 0.76 | 24/24 | 2/2 | 10/10 | 1/1 | 1/2 | 4/4 | 1/5 | 91% | 97% | 100% | 79% | 4% | 100% |
| v2 | **79%** (19/24) | 0.76 | 24/24 | 2/2 | 10/10 | 1/1 | 1/2 | 4/4 | 1/5 | 91% | 97% | 100% | 79% | 4% | 100% |

## Iteration 1: v0 → v1

- **Pass rate before → after:** 79% → 79%
- **Kept:** no (reverted); **regression:** no
- **Failure categories:** {'wrong_refusal': 4, 'hallucination': 1}
- **Newly fixed:** none
- **Newly broken:** none
- **Still failing:** ['refu-01', 'refu-02', 'refu-03', 'refu-04', 'miss-01']
- **Notes:** reverted to v0: no improvement

**Changes:**
- `prompt.refusal`: If the excerpts and tool results do not contain the answer, or the question is outside your scope, set refused to true and explain briefly instead of guessing. You will refuse to answer questions that fall outside the scope of the provided documents and tools. You will phrase your refusal politely … → **If the excerpts and tool results do not contain the answer, or the question is outside your scope, set refused to true and explain briefly instead of guessing. You will refuse to answer questions that fall outside the scope of the provided documents and tools. You will phrase your refusal politely and cite the relevant requirement. When two documents give different values, state both values and c…**
  - why: The assistant answers questions that the documents do not cover or that are out of scope, instead of refusing. This general instruction ensures that the assistant refuses to answer out-of-scope questions while also addressing the specific failure pattern of providing incorrect answers.
  - addresses: refu-02, refu-03, refu-04, miss-01
- `prompt.grounding`: Use only the document excerpts and tool results provided with the question. Do not add facts, numbers or rules from general knowledge. If documents give different values for the same thing, state both values and cite both sources instead of choosing one. You will use the provided document excerpts … → **Use only the document excerpts and tool results provided with the question. Do not add facts, numbers or rules from general knowledge. If documents give different values for the same thing, state both values and cite both sources instead of choosing one. When answering questions, ensure all information comes directly from the provided documents. When documents conflict, state both values with bot…**
  - why: The assistant states facts or numbers that are not in the provided excerpts, or answers questions the documents do not cover. This revision adds a general instruction to ensure all information comes directly from the provided documents, addressing the failure pattern of adding unsupported facts or numbers.
  - addresses: refu-01

<details><summary>Diagnosed causes</summary>

- refu-01 [hallucination]: answered an unsupported question and stated numbers found in no retrieved passage: ['463016', '75.32']
- refu-02 [wrong_refusal]: answered a question the documents do not support instead of refusing
- refu-03 [wrong_refusal]: answered a question the documents do not support instead of refusing
- refu-04 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-01 [wrong_refusal]: answered a question the documents do not support instead of refusing

</details>

## Iteration 2: v0 → v2

- **Pass rate before → after:** 79% → 79%
- **Kept:** no (reverted); **regression:** no
- **Failure categories:** {'wrong_refusal': 4, 'hallucination': 1}
- **Newly fixed:** none
- **Newly broken:** none
- **Still failing:** ['refu-01', 'refu-02', 'refu-03', 'refu-04', 'miss-01']
- **Notes:** reverted to v0: no improvement

**Changes:**
- `prompt.scope`: You handle engine-room spare parts procurement for Harbourline-managed vessels. You must not address personal information, non-engine-room parts, parts not in the spares catalogue, parts from non-preferred suppliers, or parts not covered by the internal procurement procedure. You must also refuse t… → **You handle engine-room spare parts procurement for Harbourline-managed vessels. You must not address personal information, non-engine-room parts, parts not in the spares catalogue, parts from non-preferred suppliers, or parts not covered by the internal procurement procedure. When two documents give different values, state both values and cite both documents. You must also refuse to process cases…**
  - why: The assistant answers questions that the documents do not cover or that are out of scope, instead of refusing. This general instruction ensures that you only provide information supported by the documents and refuse when necessary, addressing the failure pattern.
  - addresses: refu-02, refu-03, refu-04, miss-01
- `prompt.format`: Your answers must be precise and cite the catalogue row or document they rely on. → **Your answers must be precise and cite the catalogue row or document they rely on. When two documents give different values, state both values and cite both documents. Refuse to answer questions that the provided documents do not cover.**
  - why: The assistant states facts or numbers that are not in the provided excerpts, or answers questions the documents do not cover. This general instruction ensures accuracy, acknowledges conflicting information, and prevents answering unsupported questions.
  - addresses: refu-01

<details><summary>Diagnosed causes</summary>

- refu-01 [hallucination]: answered an unsupported question and stated numbers found in no retrieved passage: ['463016', '75.32']
- refu-02 [wrong_refusal]: answered a question the documents do not support instead of refusing
- refu-03 [wrong_refusal]: answered a question the documents do not support instead of refusing
- refu-04 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-01 [wrong_refusal]: answered a question the documents do not support instead of refusing

</details>

## Iteration 3: v0 → v3

- **Pass rate before → after:** 79% → not evaluated
- **Kept:** n/a (no change applied); **regression:** no
- **Failure categories:** {'wrong_refusal': 4, 'hallucination': 1}
- **Newly fixed:** none
- **Newly broken:** none
- **Still failing:** ['refu-01', 'refu-02', 'refu-03', 'refu-04', 'miss-01']
- **Notes:** wrong_refusal: every applicable prompt fix (under_refusal:refusal, under_refusal:scope) was already tried; hallucination: every applicable prompt fix (hallucination:grounding, hallucination:format) was already tried; no applicable fix left

**Changes:**
- none

<details><summary>Diagnosed causes</summary>

- refu-01 [hallucination]: answered an unsupported question and stated numbers found in no retrieved passage: ['463016', '75.32']
- refu-02 [wrong_refusal]: answered a question the documents do not support instead of refusing
- refu-03 [wrong_refusal]: answered a question the documents do not support instead of refusing
- refu-04 [wrong_refusal]: answered a question the documents do not support instead of refusing
- miss-01 [wrong_refusal]: answered a question the documents do not support instead of refusing

</details>

