from pathlib import Path

import pytest

from forgeai.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(provider="mock", cache_dir=tmp_path / "cache", use_llm_judge=False)
