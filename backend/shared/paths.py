"""Filesystem locations used by the backend, resolved from this file (not the working directory).

Brief-Ready/
    backend/shared/knowledge/       YAML knowledge files (decision areas, vague terms, ...)
    backend/shared/llm/prompts/     versioned prompt templates
    backend/orchestration/templates/ Jinja template for the exported brief
    tests/mock_data/llm_responses/  saved, labelled LLM responses (the fixture provider)
"""

from __future__ import annotations

from pathlib import Path

SHARED_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SHARED_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent

KNOWLEDGE_DIR = SHARED_DIR / "knowledge"
PROMPTS_DIR = SHARED_DIR / "llm" / "prompts"
TEMPLATES_DIR = BACKEND_DIR / "orchestration" / "templates"
DEFAULT_FIXTURE_DIR = PROJECT_ROOT / "tests" / "mock_data" / "llm_responses"
DATA_DIR = PROJECT_ROOT / "data"
