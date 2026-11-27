"""Heuristic responders used by the mock provider, keyed by prompt name.

These exist so the orchestration, UI and tests can run without a model. They are
deliberately simple (keyword overlap, extractive answers) and are never used for
the committed demo results. Responders are added alongside each pipeline stage.
"""

from __future__ import annotations

from typing import Callable

DEFAULT_RESPONDERS: dict[str, Callable[[dict], dict | str]] = {}


def responder(name: str):
    def wrap(fn):
        DEFAULT_RESPONDERS[name] = fn
        return fn

    return wrap
