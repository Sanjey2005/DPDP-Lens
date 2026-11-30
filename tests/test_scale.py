"""Task 4.4: the scalability script's arithmetic and chart (no Docker)."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "scale_run", Path(__file__).parents[1] / "scripts/scale/run.py"
)
scale = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scale)


def job(status, attempts, started, finished, pages):
    return {
        "status": status,
        "attempts": attempts,
        "started": started,
        "finished": finished,
        "pages": pages,
    }


def test_summary_and_chart():
    run = scale.summarize(
        2,
        [
            job("done", 1, 100.0, 130.0, 5),
            job("done", 2, 101.0, 160.0, 4),
            job("failed", 3, 102.0, 150.0, 0),
            job("failed", 1, 103.0, 110.0, 0),
        ],
    )
    assert run["seconds"] == 60.0 and run["pages_per_hour"] == 540.0
    assert run["failure_rate"] == 0.5 and run["retry_rate"] == 0.5
    assert run["attempts"] == 7 and run["retried_jobs"] == 2
    zero = run | {"workers": 4, "failure_rate": 0.0, "retry_rate": 0.0}
    svg = scale.svg({"runs": [run, zero]})
    assert ET.fromstring(svg).tag.endswith("svg")
    assert "50.0%" in svg and "540" in svg
