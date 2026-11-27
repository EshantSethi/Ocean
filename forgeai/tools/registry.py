"""Tool registry: the only capabilities a generated agent can be given.

Every tool has a pydantic input model, so arguments proposed by a model are
validated before anything runs. Tools return text; failures come back as a
structured error result instead of an exception, so the agent can recover.
There is intentionally no code-execution or shell tool.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, ValidationError

from ..models import ToolCallRecord


class ToolError(Exception):
    """Expected, user-facing tool failure (bad input, no rows, API down)."""


@dataclass
class ToolContext:
    corpus_folder: Path | None = None
    csv_files: list[str] = field(default_factory=list)  # doc ids of CSVs in the corpus
    http_client: object | None = None  # injectable httpx.Client for tests
    today: str | None = None  # fixed "today" for reproducible tests (YYYY-MM-DD)


@dataclass
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    func: Callable[[BaseModel, ToolContext], str]
    # Plain-language statement of when an agent needs this tool; used in tool selection prompts.
    use_when: str
    # Words in the requirements that justify this tool. The generator refuses to attach a tool
    # whose justification shares none of these with the requirements (see generator.gate_tools).
    trigger_terms: tuple[str, ...]
    # Stricter terms: a required topic containing one of these is a capability this tool provides
    # (e.g. "check weather at the port"), not something the documents must contain.
    capability_terms: tuple[str, ...] = ()
    requires_csv: bool = False

    def spec(self) -> dict:
        schema = self.input_model.model_json_schema()
        return {
            "name": self.name,
            "description": self.description,
            "use_when": self.use_when,
            "arguments": schema.get("properties", {}),
            "required": schema.get("required", []),
        }


REGISTRY: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    REGISTRY[tool.name] = tool
    return tool


def run_tool(name: str, arguments: dict, ctx: ToolContext, allowed: list[str] | None = None) -> ToolCallRecord:
    if allowed is not None and name not in allowed:
        return ToolCallRecord(tool=name, arguments=arguments, ok=False,
                              output=f"tool '{name}' is not available to this agent")
    tool = REGISTRY.get(name)
    if tool is None:
        return ToolCallRecord(tool=name, arguments=arguments, ok=False, output=f"unknown tool '{name}'")
    try:
        args = tool.input_model.model_validate(arguments or {})
    except ValidationError as exc:
        msg = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:3])
        return ToolCallRecord(tool=name, arguments=arguments, ok=False, output=f"invalid arguments: {msg}")
    try:
        return ToolCallRecord(tool=name, arguments=arguments, ok=True, output=tool.func(args, ctx))
    except ToolError as exc:
        return ToolCallRecord(tool=name, arguments=arguments, ok=False, output=str(exc))
    except Exception as exc:  # unexpected bug in a tool should not crash an eval run
        return ToolCallRecord(tool=name, arguments=arguments, ok=False,
                              output=f"tool failed: {exc.__class__.__name__}: {exc}")


# Most specific first: "delivery date calculation" is a date task, not arithmetic.
_CAPABILITY_ORDER = ("weather", "datetime", "calculator", "csv_lookup")


def tool_for_topic(topic: str) -> str | None:
    """Tool whose strict capability terms appear in the topic's own wording, if any."""
    text = topic.lower()
    tools = load_builtin_tools()
    for name in _CAPABILITY_ORDER:
        if name in tools and any(term in text for term in tools[name].capability_terms):
            return name
    return None


def tool_for_capability(topic: str, capabilities: list[str]) -> str | None:
    """Name of the tool that serves `topic`, if the topic is one of the requested capabilities."""
    from ..textutil import overlap_ratio

    if not any(overlap_ratio(topic, c) >= 0.5 or overlap_ratio(c, topic) >= 0.5 for c in capabilities):
        return None
    return tool_for_topic(topic)


def load_builtin_tools() -> dict[str, Tool]:
    # Importing the modules registers the tools.
    from . import calculator, csv_lookup, datetime_tool, weather  # noqa: F401

    return REGISTRY
