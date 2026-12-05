"""Exercise the documented two-service example through the installed CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def test_installed_cli_traces_the_rabbitmq_example(tmp_path):
    root = Path(__file__).resolve().parents[1] / "examples" / "rabbitmq-routing"
    cache = tmp_path / "cache"
    env = dict(os.environ, GRAPHIFY_ROOT=str(root), GRAPHIFY_CACHE=str(cache),
               GRAPHIFY_TRANSCRIPTS="")
    env.pop("PYTHONPATH", None)

    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "graphify", *args],
            cwd=tmp_path, env=env, capture_output=True, text=True,
            check=True, timeout=30,
        )

    # Run outside the checkout so imports must resolve to the installed package.
    run("build", "--summary", str(cache / "ARCHITECTURE_GRAPH.md"))
    records = json.loads(run("--json", "key", "orders.events.completed").stdout)
    assert len(records) == 1
    key = records[0]
    assert key["key"] == "orders.events.completed"
    assert [p["service"] for p in key["publishers"]] == ["orders"]
    assert {(s["service"], s["via"]) for s in key["subscribers"]} == {
        ("billing", "queueBind"), ("billing", "dispatch"),
    }
    assert {p["type"] for p in key["payloads"]} == {"OrderCompleted"}

    missing = subprocess.run(
        [sys.executable, "-m", "graphify", "--json", "key", "missing.events.key"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30,
    )
    assert missing.returncode != 0
    assert "no routing key matching" in missing.stderr
