import httpx
import pytest

from forgeai.tools.calculator import evaluate
from forgeai.tools.registry import ToolContext, ToolError, load_builtin_tools, run_tool

from .conftest import FIXTURES

TOOLS = load_builtin_tools()


@pytest.fixture
def ctx():
    return ToolContext(corpus_folder=FIXTURES / "mini_corpus", csv_files=["hotels.csv"], today="2026-11-27")


def test_registry_has_four_tools_with_schemas():
    assert set(TOOLS) == {"calculator", "csv_lookup", "weather", "datetime"}
    for tool in TOOLS.values():
        spec = tool.spec()
        assert spec["description"] and spec["use_when"] and spec["arguments"]


@pytest.mark.parametrize("expr, value", [("2 + 3 * 4", 14), ("round(10 / 3, 2)", 3.33), ("2^3", 8),
                                         ("max(1, 7) - abs(-2)", 5), ("-(4)", -4)])
def test_calculator(expr, value):
    assert evaluate(expr) == value


@pytest.mark.parametrize("expr", ["__import__('os').system('ls')", "open('x')", "2 ** 1000", "1/0", "a + 1",
                                  "(lambda: 1)()"])
def test_calculator_rejects_unsafe_or_invalid(expr):
    with pytest.raises(ToolError):
        evaluate(expr)


def test_run_tool_validates_and_wraps_errors(ctx):
    assert run_tool("calculator", {"expression": "6*7"}, ctx).output == "6*7 = 42"
    bad = run_tool("calculator", {}, ctx)
    assert not bad.ok and "invalid arguments" in bad.output
    assert not run_tool("calculator", {"expression": "1/0"}, ctx).ok
    assert not run_tool("shell", {"cmd": "ls"}, ctx).ok
    blocked = run_tool("weather", {"location": "Oslo"}, ctx, allowed=["calculator"])
    assert not blocked.ok and "not available" in blocked.output


def test_csv_lookup(ctx):
    out = run_tool("csv_lookup", {"where": {"City": "rotterdam"}}, ctx)
    assert out.ok and "hotels.csv#2" in out.output and "Maas Hotel" in out.output
    assert "2 matching" in run_tool("csv_lookup", {"where": {"approved": "yes"}}, ctx).output
    assert "No rows" in run_tool("csv_lookup", {"search": "Tokyo"}, ctx).output
    unknown = run_tool("csv_lookup", {"where": {"colour": "red"}}, ctx)
    assert not unknown.ok and "unknown column" in unknown.output
    assert not run_tool("csv_lookup", {"search": "x"}, ToolContext()).ok


def test_datetime(ctx):
    assert "2026-11-27 (Friday)" in run_tool("datetime", {"operation": "today"}, ctx).output
    assert "2026-12-07" in run_tool("datetime", {"operation": "add_days", "days": 10}, ctx).output
    between = run_tool("datetime", {"operation": "days_between", "date": "2026-11-27", "end_date": "2026-12-04"}, ctx)
    assert "7 calendar days (5 weekdays)" in between.output
    assert not run_tool("datetime", {"operation": "add_days", "date": "27/11/2026", "days": 1}, ctx).ok


def _fake_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_weather_formats_forecast(ctx):
    def handler(request):
        if "geocoding" in request.url.host:
            return httpx.Response(200, json={"results": [{"name": "Rotterdam", "country": "Netherlands",
                                                          "latitude": 51.9, "longitude": 4.5}]})
        return httpx.Response(200, json={"daily": {"time": ["2026-11-27"], "temperature_2m_min": [3],
                                                   "temperature_2m_max": [8], "precipitation_sum": [1.2],
                                                   "wind_speed_10m_max": [30]}})
    ctx.http_client = _fake_client(handler)
    out = run_tool("weather", {"location": "Rotterdam", "days": 1}, ctx)
    assert out.ok and "Rotterdam, Netherlands" in out.output and "3-8 °C" in out.output


def test_weather_handles_unknown_place_and_outage(ctx):
    ctx.http_client = _fake_client(lambda r: httpx.Response(200, json={}))
    assert "not found" in run_tool("weather", {"location": "Nowhere"}, ctx).output
    ctx.http_client = _fake_client(lambda r: httpx.Response(503))
    out = run_tool("weather", {"location": "Oslo"}, ctx)
    assert not out.ok and "unavailable" in out.output
