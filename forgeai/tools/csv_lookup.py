"""Exact lookups over CSV files in the agent's own corpus.

Retrieval over CSV rows is fuzzy; this tool gives precise filtering
("supplier = X and stock > 0") and returns row numbers that match the
chunk ids used in citations (`file.csv#<row>`).
"""

from __future__ import annotations

import csv
import io
import json

from pydantic import BaseModel, Field

from .registry import Tool, ToolContext, ToolError, register

MAX_ROWS = 20


class CsvLookupInput(BaseModel):
    file: str | None = Field(None, description="CSV file name; may be omitted when the corpus has one CSV")
    where: dict[str, str] = Field(default_factory=dict,
                                  description="column -> value filters; case-insensitive substring match")
    search: str | None = Field(None, description="free text that must appear somewhere in the row")
    limit: int = Field(10, ge=1, le=MAX_ROWS)


def _resolve_file(args: CsvLookupInput, ctx: ToolContext) -> str:
    if not ctx.csv_files or ctx.corpus_folder is None:
        raise ToolError("this agent has no CSV files")
    if args.file is None:
        if len(ctx.csv_files) == 1:
            return ctx.csv_files[0]
        raise ToolError(f"specify 'file', one of: {ctx.csv_files}")
    for name in ctx.csv_files:
        if args.file in (name, name.rsplit("/", 1)[-1]):
            return name
    raise ToolError(f"unknown CSV '{args.file}', available: {ctx.csv_files}")


def _run(args: CsvLookupInput, ctx: ToolContext) -> str:
    name = _resolve_file(args, ctx)
    text = (ctx.corpus_folder / name).read_text(errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    columns = {c.strip().lower(): c for c in (reader.fieldnames or [])}
    for col in args.where:
        if col.strip().lower() not in columns:
            raise ToolError(f"unknown column '{col}', columns are: {list(columns.values())}")

    matches = []
    for row_no, row in enumerate(reader, start=1):
        ok = all(
            str(value).strip().lower() in (row.get(columns[col.strip().lower()]) or "").lower()
            for col, value in args.where.items()
        )
        if ok and args.search:
            ok = args.search.lower() in " ".join(str(v) for v in row.values()).lower()
        if ok:
            matches.append({"row_id": f"{name}#{row_no}", **{k: v for k, v in row.items() if k}})
    if not matches:
        return f"No rows in {name} match {args.where or ''} {args.search or ''}".strip()
    shown = matches[: args.limit]
    note = f" (showing {len(shown)} of {len(matches)})" if len(matches) > len(shown) else ""
    return f"{len(matches)} matching row(s) in {name}{note}:\n" + json.dumps(shown, indent=1)


register(Tool(
    name="csv_lookup",
    description="Filters rows of a CSV file in the document collection by column values or free text.",
    input_model=CsvLookupInput,
    func=_run,
    use_when="the documents include a CSV table (catalogue, price list, register) that users ask about",
    capability_terms=(),
    trigger_terms=("csv", "catalog", "table", "list of", "inventory", "stock", "part", "price list", "register",
                   "lookup", "look up", "record", "spreadsheet", "availability"),
    requires_csv=True,
))
