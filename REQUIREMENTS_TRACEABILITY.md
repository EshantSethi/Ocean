# Requirements traceability

Maps each of the nine mandatory requirements to its implementation files and tests.

| # | Requirement | Implementation | Tests | Status |
|---|---|---|---|---|
| 1 | Intake interviewer | `forgeai/intake.py`, `prompts/intake_analyze.md`, `prompts/intake_finalize.md` | `tests/test_intake_groundability.py` | implemented, tested with mock provider |
| 2 | Groundability guard | `forgeai/groundability.py`, `prompts/groundability_*.md`, `forgeai/textutil.py` (quote verification) | `tests/test_intake_groundability.py` | implemented, tested with mock provider |
| 3 | Agent generator | `forgeai/generator.py`, `prompts/generator_agent.md`, `forgeai/models.py` (AgentDefinition), `forgeai/tools/` | `tests/test_generator_runner.py`, `tests/test_tools.py` | implemented, tested with mock provider |
| 4 | Eval generator | `forgeai/evalgen.py`, `prompts/evalgen_*.md` | `tests/test_evalgen_judge.py` | implemented, tested with mock provider |
| 5 | Judge | `forgeai/judge.py`, `prompts/judge_fact.md` | `tests/test_evalgen_judge.py` | implemented, tested with mock provider |
| 6 | Critic–optimizer loop | `forgeai/diagnose.py`, `forgeai/optimizer.py`, `prompts/optimizer_section.md`, `forgeai/pipeline.py` (`optimize_loop`) | `tests/test_optimizer_pipeline.py` | implemented, tested with mock provider |
| 7 | Honest reporting | `forgeai/report.py`, `forgeai/pipeline.py` (`report`) | `tests/test_optimizer_pipeline.py` | implemented, tested with mock provider |
| 8 | Runnable product | `forgeai/runner.py`, `forgeai/cli.py` (`chat`) | `tests/test_generator_runner.py` | implemented, tested with mock provider |
| 9 | Two full demonstrations | `demos/hr_policy/`, `demos/ship_spares/`, `runs/` (pending real-model runs) | `tests/test_optimizer_pipeline.py` (mock end-to-end, both demos + unseen corpus) | pipeline done; real-model runs pending |
