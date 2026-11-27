"""Integration tests against a real local model. Run with: pytest -m ollama

Assertions are structural (artifacts exist and validate, limits respected, report
matches results). They never assert a minimum score: the model decides that.
"""

import json

import pytest

from forgeai.config import Settings
from forgeai.intake import no_answers
from forgeai.llm.client import make_llm
from forgeai.models import AgentDefinition, EvalSet, Scorecard
from forgeai.pipeline import FactoryRun
from forgeai.runner import Agent

from .conftest import FIXTURES

pytestmark = pytest.mark.ollama


@pytest.fixture(scope="module")
def real_llm():
    settings = Settings.from_env()
    settings.provider = "ollama"
    llm = make_llm(settings)
    ok, detail = llm.provider.available()
    if not ok:
        pytest.skip(detail)
    return llm


def test_unseen_brief_runs_unattended(real_llm, tmp_path):
    corpus = FIXTURES / "unseen_corpus"
    run = FactoryRun((corpus / "brief.txt").read_text(), corpus / "docs", tmp_path / "run", real_llm)
    run.run_all(no_answers)

    req = json.loads((run.out / "requirements.json").read_text())
    assert len(req["questions"]) <= 5
    # The brief asks for lab-report grading criteria, which no document covers.
    assert any("grad" in t.lower() for t in req["unsupported_requirements"] + req["must_refuse"])

    definition = AgentDefinition.model_validate_json((run.out / "agent_final.json").read_text())
    assert "weather" not in {t.name for t in definition.tools}

    evalset = EvalSet.model_validate_json((run.out / "evalset.json").read_text())
    assert len(evalset.cases) >= 20
    assert len(run.iterations) <= 3

    cards = [Scorecard(**c) for c in json.loads((run.out / "scorecards.json").read_text())]
    final = next(c for c in cards if c.agent_version == definition.provenance.version)
    assert f"({final.n_passed}/{final.n_cases}" in (run.out / "report.md").read_text()

    agent = Agent.load(run.out / "agent_final.json", real_llm)
    assert agent.ask("What is the recipe for chocolate cake?").refused
