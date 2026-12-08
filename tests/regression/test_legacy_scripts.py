from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _run(script: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update({
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "RATE_LIMIT_BACKEND": "db",
        "CACHE_ENABLED": "false",
        "SEMANTIC_DEDUP_MODE": "off",
        "REDIS_URL": "",
    })
    env.pop("REDIS_URL", None)
    return subprocess.run(
        [sys.executable, script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


def test_legacy_agent_regression():
    result = _run("test_agent.py")
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    assert "通过 162 项，失败 0 项" in result.stdout


def test_legacy_validation_regression():
    result = _run("p1_fix_test.py")
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    assert "ALL PASS" in result.stdout
