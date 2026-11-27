"""Disk cache for completions, keyed by everything that affects the output.

Makes re-runs cheap and lets a demo be replayed exactly. Mock calls are never cached.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


class DiskCache:
    def __init__(self, directory: Path):
        self.directory = directory / "llm"
        self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(**parts) -> str:
        blob = json.dumps(parts, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> dict | None:
        path = self.directory / f"{key}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except json.JSONDecodeError:
            return None

    def put(self, key: str, value: dict) -> None:
        (self.directory / f"{key}.json").write_text(json.dumps(value, ensure_ascii=False))
