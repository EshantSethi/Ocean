"""Headless UI smoke test: drive the Streamlit app through a full mock build."""

import shutil

import pytest
from streamlit.testing.v1 import AppTest

from forgeai.config import PROJECT_ROOT

APP = str(PROJECT_ROOT / "app" / "streamlit_app.py")


@pytest.fixture
def ui_run_dir():
    out = PROJECT_ROOT / "runs" / "ui" / "test_ui_run"
    shutil.rmtree(out, ignore_errors=True)
    yield out
    shutil.rmtree(out, ignore_errors=True)


def test_full_mock_build_through_the_ui(ui_run_dir, monkeypatch, tmp_path):
    monkeypatch.setenv("FORGEAI_PROVIDER", "mock")
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.checkbox(key="mock").check().run()
    assert any("Test mode" in w.value for w in at.warning)
    at.radio(key="doc_source").set_value("Demo A: HR policy").run()
    at.text_input(key="run_name").set_value("test_ui_run").run()
    at.button(key="start").click().run()
    assert not at.exception, at.exception
    assert at.subheader[0].value == "Intake interview"
    at.button(key="continue").click().run()  # no answers -> recorded assumptions
    assert at.subheader[0].value.startswith("Review requirements")
    at.button(key="approve").click().run()  # human checkpoint -> build stage
    at.run()
    assert not at.exception, at.exception
    assert (ui_run_dir / "report.md").exists()
    assert '"approved_by_human": true' in (ui_run_dir / "requirements.json").read_text()
    assert any("Agent built" in s.value for s in at.success)

    # Inspect and chat views work on the run that was just built.
    at.sidebar.radio[0].set_value("Inspect a run").run()
    assert not at.exception, at.exception
    at.selectbox[0].set_value("runs/ui/test_ui_run").run()
    assert any("MOCK RUN" in m.value for m in at.markdown)

    at.sidebar.radio[0].set_value("Chat with an agent").run()
    at.selectbox[0].set_value("runs/ui/test_ui_run/agent_final.json").run()
    at.chat_input[0].set_value("How many days of annual leave do employees get?").run()
    assert not at.exception, at.exception
    assert any("Sources" in m.value for m in at.markdown)
