import json

from llm_bench.leaderboard import ALL_IDS, collect_rows, render
from llm_bench.tests import BENCHMARK_REVISION


def _write(tmp_path, name, revision, ids):
    data = {"timestamp": "2026-10-02T00:00:00", "runs": [{"model": name, "provider": "x",
            "results": [{"test_id": t, "score": 1.0} for t in ids]}]}
    if revision:
        data["benchmark_revision"] = revision
    f = tmp_path / f"{name}.json"
    f.write_text(json.dumps(data))
    return f


def test_partial_never_scored_and_revision_stated(tmp_path):
    full = _write(tmp_path, "full", BENCHMARK_REVISION, ALL_IDS)
    part = _write(tmp_path, "part", None, ALL_IDS[:2])
    md = render(*collect_rows([full, part], tmp_path))
    assert "2026-10-02" in md
    assert "| full | x | 1.000 |" in md
    assert f"partial (2/{len(ALL_IDS)})" in md
    assert ALL_IDS[5] in md.split("## Partial runs")[1]
    assert "(uncalibrated)" in md
