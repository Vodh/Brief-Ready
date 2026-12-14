"""Fixture provider: saved responses for the offline demo and for tests.

Results from this provider carry `from_fixture=True`, and the UI must label them as saved responses. A fixture only answers the exact request it was saved for. Any other
input raises ProviderUnavailable, so the provider never returns evidence for the wrong text.

Fixture file format (JSON, one per task + request):
    {
      "task": "extract",
      "input_sha256": "<sha256 of the exact original request text>",
      "label": "Saved demo response: <what it is>",
      "key": "<optional fixture_key, e.g. REQ-004 for one item's interpretations>",
      "response": { ...data matching the task's schema... }
    }
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from backend.shared.llm.base import LLMProvider, LLMRequest, ProviderUnavailable

FIXTURE_MODEL = "saved-responses"


def input_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_fixture(
    task: str, untrusted_input: str, response: Any, label: str, key: str = ""
) -> dict[str, Any]:
    """Build a fixture record (use it to save a reviewed live response as a fixture)."""
    record: dict[str, Any] = {
        "task": task,
        "input_sha256": input_hash(untrusted_input),
        "label": label,
        "response": response,
    }
    if key:
        record["key"] = key
    return record


class FixtureProvider(LLMProvider):
    name = "fixture"
    model = FIXTURE_MODEL
    is_fixture = True

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def is_configured(self) -> bool:
        return self.directory.is_dir()

    def generate(self, request: LLMRequest) -> str:
        wanted = input_hash(request.untrusted_input)
        for path in sorted(self.directory.glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (
                record.get("task") == request.task
                and record.get("input_sha256") == wanted
                and record.get("key", "") == request.fixture_key
            ):
                return json.dumps(record["response"])
        raise ProviderUnavailable(f"no saved response for task '{request.task}' and this request")


class RecordingProvider(LLMProvider):
    """Wraps a live provider and keeps every raw response, so a reviewed live run can be saved as
    fixtures (`save_recording`). It changes nothing about what the chain receives."""

    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.records: list[tuple[str, str, str, str]] = []  # (task, key, untrusted input, raw)

    def is_configured(self) -> bool:
        return self.inner.is_configured()

    def generate(self, request: LLMRequest) -> str:
        raw = self.inner.generate(request)
        self.records.append((request.task, request.fixture_key, request.untrusted_input, raw))
        return raw


def save_recording(
    recorder: RecordingProvider, directory: Path, name: str, label: str
) -> list[Path]:
    """Write the last response per task (the schema retry, if one happened, comes last) as
    fixture files named <name>_<task>.json. Responses that are not valid JSON are skipped."""
    latest: dict[tuple[str, str], tuple[str, str]] = {}
    for task, key, untrusted, raw in recorder.records:
        latest[(task, key)] = (untrusted, raw)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for (task, key), (untrusted, raw) in latest.items():
        try:
            response = json.loads(raw)
        except json.JSONDecodeError:
            continue
        suffix = f"{task}_{key}" if key else task
        path = directory / f"{name}_{suffix}.json"
        record = make_fixture(task, untrusted, response, f"{label} ({suffix})", key)
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    return written
