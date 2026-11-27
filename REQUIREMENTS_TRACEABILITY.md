# Requirements traceability

Maps each of the nine mandatory requirements to its implementation files and tests.

| # | Requirement | Implementation | Tests | Status |
|---|---|---|---|---|
| 1 | Intake interviewer | `forgeai/intake.py`, `prompts/intake_analyze.md`, `prompts/intake_finalize.md` | `tests/test_intake_groundability.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 2 | Groundability guard | `forgeai/groundability.py`, `prompts/groundability_*.md`, `forgeai/textutil.py` (quote verification) | `tests/test_intake_groundability.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 3 | Agent generator | `forgeai/generator.py`, `prompts/generator_agent.md`, `forgeai/models.py` (AgentDefinition), `forgeai/tools/` | `tests/test_generator_runner.py`, `tests/test_tools.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 4 | Eval generator | `forgeai/evalgen.py`, `prompts/evalgen_*.md` | `tests/test_evalgen_judge.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 5 | Judge | `forgeai/judge.py`, `prompts/judge_fact.md` | `tests/test_evalgen_judge.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 6 | Critic–optimizer loop | `forgeai/diagnose.py`, `forgeai/optimizer.py`, `prompts/optimizer_section.md`, `forgeai/pipeline.py` (`optimize_loop`) | `tests/test_optimizer_pipeline.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 7 | Honest reporting | `forgeai/report.py`, `forgeai/pipeline.py` (`report`) | `tests/test_optimizer_pipeline.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 8 | Runnable product | `forgeai/runner.py`, `forgeai/cli.py` (`chat`) | `tests/test_generator_runner.py` | done; unit-tested (mock) and exercised in 4 real-model runs |
| 9 | Two full demonstrations | `demos/hr_policy/`, `demos/ship_spares/`, `runs/hr_policy/`, `runs/ship_spares/` (+ `runs/unseen_lab_safety/`, `runs/blind_sports_centre/`) | `tests/test_optimizer_pipeline.py` (mock end-to-end, both demos + unseen corpus) | done: complete artifacts of both demos committed (qwen2.5:7b-instruct, commit 056ed08) |

## Evidence in the committed runs

| # | Where to look |
|---|---|
| 1 | `runs/*/requirements.md`: questions asked (2–5), answers or recorded assumptions |
| 2 | `runs/*/groundability.json`: verified quotes; unsupported topics flagged in all four runs (salary/payroll, market prices/INR, grading criteria, diet plans) |
| 3 | `runs/*/agent_final.json`, `generation_notes.json`: why each tool was attached or rejected |
| 4 | `runs/*/evalset.json`: 20–24 generated cases per run, prompt hashes, 19 rejected candidates with reasons |
| 5 | `runs/*/results_iter*.json`: per-case metrics, fact checks with method, LLM-judge quotes |
| 6 | `runs/hr_policy/iteration_log.md` (kept change, logged regression and revert), `runs/ship_spares/iteration_log.md` |
| 7 | `runs/*/report.md`: final scores, remaining failures with diagnosis, limitations |
| 8 | `forgeai chat runs/hr_policy/agent_final.json` and `runs/ship_spares/agent_final.json` (same runner, no code changes) |
| 9 | `runs/hr_policy/`, `runs/ship_spares/` |
