import json

import pytest

from forgeai.corpus import Corpus
from forgeai.generator import BASELINE, gate_tools, generate_agent
from forgeai.groundability import apply_findings, check_groundability
from forgeai.models import AgentDefinition, Requirements
from forgeai.runner import MAX_TOOL_STEPS, Agent, load_definition

from .conftest import FIXTURES, mock_llm

MINI = FIXTURES / "mini_corpus"


def _req(must_answer, capabilities=(), brief="b"):
    return Requirements(brief=brief, objective="Answer staff travel questions", scope="travel and IT rules",
                        audience="office staff", tone="friendly", must_answer=list(must_answer), must_refuse=[],
                        knowledge_sources=[], required_capabilities=list(capabilities))


@pytest.fixture
def corpus():
    return Corpus.build(MINI)


def _build(settings, corpus, req, responders=None):
    llm = mock_llm(settings, responders)
    report = check_groundability(req, corpus, llm)
    req = apply_findings(req, report)
    return generate_agent(req, report, corpus, llm, embeddings_available=False)


def test_generated_definition_is_complete_and_valid(settings, corpus):
    req = _req(["daily meal allowance international trips", "company pension scheme contributions"])
    definition, notes = _build(settings, corpus, req)
    assert definition.prompt.grounding.startswith(BASELINE["grounding"])
    assert definition.prompt.citation.startswith(BASELINE["citation"])
    assert any("pension" in t for t in definition.disallowed_topics)
    assert all("pension" not in t for t in definition.allowed_topics)
    assert definition.corpus.path == "tests/fixtures/mini_corpus"
    assert definition.provenance.provider == "mock"
    assert definition.retrieval.use_embeddings is False and definition.retrieval.bm25_weight == 1.0
    assert any("chunk size" in n for n in notes)
    # round-trips through JSON as a standalone file
    assert AgentDefinition.model_validate_json(definition.model_dump_json()) == definition


def test_tool_gate_keeps_only_needed_tools(settings, corpus):
    # The mock generator proposes every tool; only requirement-backed ones survive.
    req = _req(["daily meal allowance", "laptop password rules"])
    definition, notes = _build(settings, corpus, req)
    assert [t.name for t in definition.tools] == []
    assert any("rejected 'weather'" in n for n in notes)

    req = _req(["hotel nightly rates in the hotel list", "meal allowance"],
               capabilities=["calculate trip cost totals", "check weather forecast at the destination"])
    names = {t.name for t in _build(settings, corpus, req)[0].tools}
    assert names == {"calculator", "weather", "csv_lookup"}


def test_tool_gate_rejects_csv_lookup_without_csv(settings, tmp_path):
    (tmp_path / "a.md").write_text("# Rules\nThe catalogue of parts is maintained by stores.\n")
    corpus = Corpus.build(tmp_path)
    from forgeai.generator import _GeneratedTool
    selected, notes = gate_tools([_GeneratedTool(name="csv_lookup", justification="look up the catalogue")],
                                 _req(["parts catalogue lookup"]), corpus)
    assert selected == [] and "no CSV" in notes[0]


def test_tool_gate_ignores_unknown_and_refused_topics(settings, corpus):
    from forgeai.generator import _GeneratedTool
    req = _req(["weather forecast at the office"])
    req.unsupported_requirements = ["weather forecast at the office"]
    selected, notes = gate_tools([_GeneratedTool(name="weather"), _GeneratedTool(name="python_exec")], req, corpus)
    assert selected == []
    assert any("not in the tool registry" in n for n in notes)


def _save(definition, tmp_path):
    path = tmp_path / "agent.json"
    path.write_text(definition.model_dump_json(indent=2))
    return path


def test_runner_answers_with_citations_and_refuses(settings, corpus, tmp_path):
    definition, _ = _build(settings, corpus, _req(["daily meal allowance international trips"]))
    agent = Agent.load(_save(definition, tmp_path), mock_llm(settings))
    ans = agent.ask("What is the daily meal allowance for international trips?")
    assert not ans.refused and "60 EUR" in ans.answer
    assert ans.citations and ans.citations[0].startswith("travel_policy.md#") and ans.contract_ok
    assert agent.ask("Who won the football world cup?").refused


def test_runner_refuses_without_llm_when_nothing_retrieved(settings, corpus, tmp_path):
    definition, _ = _build(settings, corpus, _req(["meal allowance"]))
    llm = mock_llm(settings)
    agent = Agent.load(_save(definition, tmp_path), llm)
    calls = len(llm.provider.calls)
    ans = agent.ask("zzzz qqqq")
    assert ans.refused and len(llm.provider.calls) == calls


def _tool_definition(settings, corpus, tools):
    definition, _ = _build(settings, corpus, _req(["hotel nightly rates in the hotel list"]))
    definition.tools = [t for t in definition.tools if t.name in tools]
    if "csv_lookup" in tools and not definition.tools:
        from forgeai.models import ToolSelection
        definition.tools = [ToolSelection(name="csv_lookup", justification="j", requirement="r")]
    return definition


def test_runner_tool_loop_and_row_citations(settings, corpus):
    state = {"n": 0}

    def scripted(v):
        state["n"] += 1
        if v["tool_results"] == "(none)":
            return {"action": "tool", "tool": "csv_lookup", "arguments": {"where": {"city": "Rotterdam"}}}
        return {"action": "answer", "answer": "Maas Hotel costs 135 EUR per night.",
                "citations": ["hotels.csv#2", "made-up.pdf#9"], "refused": False}

    definition = _tool_definition(settings, corpus, {"csv_lookup"})
    agent = Agent.from_definition(definition, mock_llm(settings, {"runner_agent": scripted}))
    ans = agent.ask("Which hotel is approved in Rotterdam and what does it cost?")
    assert ans.tool_calls[0].ok and "Maas Hotel" in ans.tool_calls[0].output
    assert ans.citations == ["hotels.csv#2"]  # the invented citation is removed...
    assert not ans.contract_ok and "made-up.pdf#9" in ans.error  # ...and reported


def test_runner_blocks_tools_not_in_definition(settings, corpus):
    def scripted(v):
        if v["tool_results"] == "(none)":
            return {"action": "tool", "tool": "weather", "arguments": {"location": "Oslo"}}
        return {"action": "answer", "refused": True, "refusal_reason": "no data"}

    agent = Agent.from_definition(_tool_definition(settings, corpus, {"csv_lookup"}),
                                  mock_llm(settings, {"runner_agent": scripted}))
    ans = agent.ask("weather in Oslo hotel")
    assert not ans.tool_calls[0].ok and "not available" in ans.tool_calls[0].output


def test_runner_stops_endless_tool_calls(settings, corpus):
    loop = {"runner_agent": lambda v: {"action": "tool", "tool": "csv_lookup", "arguments": {"search": "Hamburg"}}}
    agent = Agent.from_definition(_tool_definition(settings, corpus, {"csv_lookup"}), mock_llm(settings, loop))
    ans = agent.ask("hotel Hamburg")
    assert len(ans.tool_calls) == MAX_TOOL_STEPS and not ans.contract_ok and "no final answer" in ans.error


def test_runner_detects_changed_documents(settings, corpus, tmp_path):
    definition, _ = _build(settings, corpus, _req(["meal allowance"]))
    definition.corpus.fingerprint = "0" * 16
    agent = Agent.from_definition(definition, mock_llm(settings))
    assert any("changed" in w for w in agent.warnings)


def test_definition_file_is_plain_json(settings, corpus, tmp_path):
    definition, _ = _build(settings, corpus, _req(["meal allowance"]))
    data = json.loads(_save(definition, tmp_path).read_text())
    assert {"prompt", "retrieval", "chunking", "tools", "output_contract", "corpus"} <= set(data)
    assert load_definition(tmp_path / "agent.json") == definition
