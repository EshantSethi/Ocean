from pathlib import Path

import pytest

from forgeai.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(provider="mock", cache_dir=tmp_path / "cache", use_llm_judge=False)


def mock_llm(settings, responders=None):
    """LLM client on the mock provider; `responders` overrides individual prompts."""
    from forgeai.llm.client import LLM
    from forgeai.llm.mock import MockProvider
    from forgeai.llm.mock_responders import DEFAULT_RESPONDERS

    return LLM(MockProvider({**DEFAULT_RESPONDERS, **(responders or {})}), settings)
