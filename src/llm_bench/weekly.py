"""Scheduled weekly run: roster -> dated results, model versions, score deltas, leaderboard."""

from __future__ import annotations

import asyncio
import json
import re
import urllib.request
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROSTER = ROOT / "schedule" / "roster.json"
WEEKLY_DIR = ROOT / "results" / "weekly"
README = ROOT / "README.md"
START, END = "<!-- weekly:start -->", "<!-- weekly:end -->"


def ollama_versions(base_url: str = "http://localhost:11434") -> dict[str, dict]:
    """Model name -> {digest, modified_at} from Ollama; empty if unreachable."""
    try:
        with urllib.request.urlopen(f"{base_url}/api/tags", timeout=10) as r:
            tags = json.load(r)["models"]
    except Exception:
        return {}
    return {m["name"]: {"digest": m["digest"], "modified_at": m["modified_at"]} for m in tags}


def failures(run: dict) -> list[dict]:
    """Tests the runner could not complete (provider/runtime exception), not low scores.

    Verifiers also use a details "error" key for wrong model answers; only the
    runner's exception path sets raw_output to "ERROR: ...".
    """
    return [
        {"test_id": r["test_id"], "error": r["details"].get("error", "")}
        for r in run["results"]
        if r.get("raw_output", "").startswith("ERROR: ")
    ]


def previous_report(before: Path) -> dict | None:
    prior = sorted(p for p in WEEKLY_DIR.glob("*.json") if p.name < before.name)
    return json.loads(prior[-1].read_text()) if prior else None


def changes(report: dict, prev: dict | None) -> list[dict]:
    """Per-model total-score change vs the previous scheduled run."""
    if not prev:
        return []
    old = {r["model"]: r for r in prev["runs"]}
    out = []
    for r in report["runs"]:
        p = old.get(r["model"])
        if not p:
            continue
        out.append({
            "model": r["model"],
            "previous_score": p["total_score"],
            "score": r["total_score"],
            "delta": round(r["total_score"] - p["total_score"], 4),
            "model_version_changed": p.get("model_version") != r.get("model_version"),
        })
    return out


def leaderboard(report: dict, path: Path) -> str:
    delta = {c["model"]: c["delta"] for c in report["score_changes"]}
    rows = sorted(report["runs"], key=lambda r: -r["total_score"])
    lines = [
        f"Latest scheduled run: `{path.relative_to(ROOT)}` "
        f"({report['timestamp'][:10]}, status **{report['status']}**, "
        f"{report['test_count']} tests, max_tokens {report['max_tokens']}).",
        "",
        "| Rank | Model | Version | Score | Routine | Stress | Change | Failed tests |",
        "|------|-------|---------|-------|---------|--------|--------|--------------|",
    ]
    for i, r in enumerate(rows, 1):
        c = r.get("cohorts", {})
        d = delta.get(r["model"])
        lines.append(
            f"| {i} | {r['model']} | {(r.get('model_version') or {}).get('digest', '?')[:12]} "
            f"| {r['total_score']:.3f} "
            f"| {c.get('routine', {}).get('mean_score', 0):.3f} "
            f"| {c.get('stress', {}).get('mean_score', 0):.3f} "
            f"| {'first run' if d is None else f'{d:+.3f}'} "
            f"| {', '.join(f['test_id'] for f in r['failures']) or 'none'} |"
        )
    return "\n".join(lines)


def update_readme(table: str) -> None:
    text = README.read_text()
    block = f"{START}\n{table}\n{END}"
    text = re.sub(re.escape(START) + ".*?" + re.escape(END), lambda _: block, text, flags=re.S)
    README.write_text(text)


def run_weekly(roster_path: Path = ROSTER, out_dir: Path = WEEKLY_DIR) -> tuple[Path, dict]:
    from llm_bench.cli import _save_results
    from llm_bench.providers import get_provider
    from llm_bench.runner import run_benchmark
    from llm_bench.tests import FULL_TESTS

    roster = json.loads(roster_path.read_text())
    max_tokens = roster.get("max_tokens", 4096)
    tests = [replace(t, max_tokens=max_tokens) for t in FULL_TESTS]
    versions = ollama_versions()

    runs, crashed = [], []
    for spec in roster["models"]:
        try:
            p = get_provider(spec.get("provider", "ollama"))
            runs.append(asyncio.run(run_benchmark(p, spec["model"], tests)))
        except Exception as e:  # whole-model failure, never dropped silently
            crashed.append({"model": spec["model"], "error": str(e)})

    path = out_dir / f"{datetime.now(timezone.utc):%Y-%m-%d}.json"
    _save_results(runs, str(path), tests)
    report = json.loads(path.read_text())
    for r in report["runs"]:
        r["model_version"] = versions.get(r["model"])
        r["failures"] = failures(r)
    report["max_tokens"] = max_tokens
    report["test_count"] = len(tests)
    report["crashed_models"] = crashed
    failed = crashed or any(r["failures"] for r in report["runs"])
    report["status"] = "failed" if failed else "complete"
    report["score_changes"] = changes(report, previous_report(path))
    path.write_text(json.dumps(report, indent=2, default=str))
    update_readme(leaderboard(report, path))
    return path, report
