"""The offline eval (saved responses) must keep the evidence contract: 0 unsupported Confirmed."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_offline_eval_has_no_unsupported_confirmed() -> None:
    run = subprocess.run(
        [sys.executable, str(ROOT / "eval" / "run_eval.py"), "--provider", "fixture"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    saved = run.stdout.strip().splitlines()[-1]
    report_json = Path(saved.split(" and ")[-1])
    report = json.loads(report_json.read_text(encoding="utf-8"))
    assert report["failures"] == []
    assert report["violations"]["pipeline"] == []
    assert report["metrics"]["unsupported_confirmed_rate"]["pipeline"].startswith("0/")
    assert report["metrics"]["exact_quote_match_rate"]["pipeline"].endswith("(100%)")
