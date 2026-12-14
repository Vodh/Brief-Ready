"""Shared pytest setup.

Puts the project root on sys.path so `backend.*` and `tests.*` import without installing the
package (pytest.ini sets `pythonpath = .` as well; this keeps a bare `python -m pytest` working
from any directory). Tests that call a real LLM are marked `live` and skip when no key is set.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
