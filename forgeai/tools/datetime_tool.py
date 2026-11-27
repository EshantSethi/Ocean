"""Current date and simple date arithmetic (adding days, counting days between dates)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

from .registry import Tool, ToolContext, ToolError, register


class DateTimeInput(BaseModel):
    operation: Literal["today", "add_days", "days_between"] = "today"
    date: str | None = Field(None, description="YYYY-MM-DD; defaults to today")
    days: int | None = Field(None, ge=-3650, le=3650, description="for add_days")
    end_date: str | None = Field(None, description="YYYY-MM-DD, for days_between")


def _parse(value: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ToolError(f"dates must be YYYY-MM-DD, got {value!r}") from exc


def _today(ctx: ToolContext) -> date:
    return _parse(ctx.today) if ctx.today else datetime.now(timezone.utc).date()


def _fmt(d: date) -> str:
    return f"{d.isoformat()} ({d.strftime('%A')})"


def _run(args: DateTimeInput, ctx: ToolContext) -> str:
    start = _parse(args.date) if args.date else _today(ctx)
    if args.operation == "today":
        now = datetime.now(timezone.utc)
        return f"Today is {_fmt(_today(ctx))}; current UTC time {now.strftime('%H:%M')}"
    if args.operation == "add_days":
        if args.days is None:
            raise ToolError("add_days needs 'days'")
        return f"{_fmt(start)} + {args.days} days = {_fmt(start + timedelta(days=args.days))}"
    if not args.end_date:
        raise ToolError("days_between needs 'end_date'")
    end = _parse(args.end_date)
    weekdays = sum(1 for i in range((end - start).days) if (start + timedelta(days=i)).weekday() < 5)
    return f"{(end - start).days} calendar days ({weekdays} weekdays) from {_fmt(start)} to {_fmt(end)}"


register(Tool(
    name="datetime",
    description="Returns today's date, adds days to a date, or counts days between two dates.",
    input_model=DateTimeInput,
    func=_run,
    use_when="answers depend on today's date, deadlines, notice periods, delivery dates or elapsed time",
    capability_terms=("today", "current date", "date calculation", "date estimate", "estimated delivery date",
                      "days between", "elapsed"),
    trigger_terms=("today", "date", "deadline", "days", "when", "notice period", "delivery", "lead time",
                   "expir", "due", "schedule", "calendar", "upcoming", "holiday", "week"),
))
