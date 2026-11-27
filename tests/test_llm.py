import json

import pytest
from pydantic import BaseModel

from forgeai.llm.base import BudgetExceeded, LLMError, LLMResult
from forgeai.llm.client import LLM, extract_json, load_prompt, render
from forgeai.llm.mock import MockProvider


class Answer(BaseModel):
    value: int
    label: str


class ScriptedProvider:
    """Returns pre-set completions in order and counts calls. Not a mock-mode provider."""

    name = "scripted"
    is_mock = False

    def __init__(self, replies):
        self.replies = list(replies)
        self.n = 0

    def complete(self, **kwargs):
        self.n += 1
        return LLMResult(text=self.replies.pop(0), prompt_tokens=10, completion_tokens=5)

    def embed(self, texts, model):
        return None

    def available(self):
        return True, ""


@pytest.fixture
def prompts_dir(tmp_path):
    d = tmp_path / "prompts"
    d.mkdir()
    (d / "demo.md").write_text("intro\n---system---\nYou are {{role}}.\n---user---\nCount {{items}}.\n")
    return d


def make(provider, settings, prompts_dir):
    llm = LLM(provider, settings)
    llm.prompts_dir = prompts_dir
    return llm


def test_extract_json_handles_fences_and_chatter():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! Here it is: {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(json.JSONDecodeError):
        extract_json("no json here")


def test_render_serialises_values_and_rejects_missing():
    assert render("x={{v}}", {"v": [1, 2]}) == "x=[\n 1,\n 2\n]"
    with pytest.raises(KeyError):
        render("{{missing}}", {})


def test_load_prompt_sections(prompts_dir):
    p = load_prompt("demo", prompts_dir)
    assert p.system == "You are {{role}}." and p.user == "Count {{items}}."
    assert len(p.sha256) == 64


def test_valid_json_first_try(settings, prompts_dir):
    provider = ScriptedProvider(['{"value": 3, "label": "ok"}'])
    out = make(provider, settings, prompts_dir).json("demo", Answer, role="r", items="x")
    assert out == Answer(value=3, label="ok") and provider.n == 1


def test_repair_retry_then_success(settings, prompts_dir):
    provider = ScriptedProvider(['{"value": "three"}', '{"value": 3, "label": "fixed"}'])
    llm = make(provider, settings, prompts_dir)
    assert llm.json("demo", Answer, role="r", items="x").label == "fixed"
    assert provider.n == 2


def test_invalid_after_repair_raises(settings, prompts_dir):
    provider = ScriptedProvider(["nope", "still nope"])
    with pytest.raises(LLMError):
        make(provider, settings, prompts_dir).json("demo", Answer, role="r", items="x")


def test_cache_hit_skips_provider(settings, prompts_dir):
    provider = ScriptedProvider(['{"value": 1, "label": "a"}'])
    make(provider, settings, prompts_dir).json("demo", Answer, role="r", items="x")
    second = make(provider, settings, prompts_dir)  # fresh client, same cache dir
    assert second.json("demo", Answer, role="r", items="x").value == 1
    assert provider.n == 1 and second.calls[0].cached


def test_budget_enforced(settings, prompts_dir):
    settings.max_llm_calls = 1
    provider = ScriptedProvider(['{"value": 1, "label": "a"}', '{"value": 2, "label": "b"}'])
    llm = make(provider, settings, prompts_dir)
    llm.json("demo", Answer, role="r", items="x")
    with pytest.raises(BudgetExceeded):
        llm.json("demo", Answer, role="r", items="y")


def test_mock_provider_is_labelled_and_uncached(settings, prompts_dir):
    llm = make(MockProvider({"demo": lambda v: {"value": len(v["items"]), "label": "mock"}}), settings, prompts_dir)
    assert llm.is_mock and llm.cache is None
    assert llm.json("demo", Answer, role="r", items="abc").value == 3


def test_mock_without_responder_fails_loudly(settings, prompts_dir):
    with pytest.raises(LLMError):
        make(MockProvider({}), settings, prompts_dir).json("demo", Answer, role="r", items="x")


def test_transient_errors_are_retried(settings, prompts_dir, monkeypatch):
    from forgeai.llm import client
    from forgeai.llm.base import TransientLLMError

    monkeypatch.setattr(client, "RETRY_BACKOFF_S", 0)

    class Flaky(ScriptedProvider):
        def complete(self, **kwargs):
            self.n += 1
            if self.n < 3:
                raise TransientLLMError("timed out")
            return LLMResult(text='{"value": 1, "label": "ok"}')

    provider = Flaky([])
    assert make(provider, settings, prompts_dir).json("demo", Answer, role="r", items="x").label == "ok"
    assert provider.n == 3

    always = Flaky([])
    always.n = -10  # keeps failing
    with pytest.raises(TransientLLMError):
        make(always, settings, prompts_dir).json("demo", Answer, role="r", items="y")
