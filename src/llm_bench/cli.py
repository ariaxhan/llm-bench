"""CLI entry point for llm-bench."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import click
from rich.console import Console

from llm_bench.display import display_progress, display_results
from llm_bench.models import BenchmarkRun
from llm_bench.providers import get_provider
from llm_bench.runner import run_multi_model
from llm_bench.tests.suite import ALL_TESTS, get_test

console = Console()


@click.group()
@click.version_option()
def main():
    """llm-bench: Benchmark local/OSS LLMs against Claude tiers."""
    pass


@main.command()
@click.argument("models", nargs=-1, required=True)
@click.option("--provider", "-p", default="ollama", help="Provider: ollama, apfel, lmstudio")
@click.option("--base-url", "-u", default=None, help="Custom endpoint URL")
@click.option("--tests", "-t", default=None, help="Comma-separated test IDs (default: all)")
@click.option("--details", "-d", is_flag=True, help="Show detailed output per test")
@click.option("--output", "-o", default=None, help="Save results to JSON file")
@click.option("--category", "-c", default=None, help="Run only tests in this category")
@click.option("--hard", is_flag=True, help="Run hard mode tests only")
@click.option("--agentic", is_flag=True, help="Run agentic capability tests only")
@click.option("--adversarial", is_flag=True, help="Run adversarial tests only")
@click.option("--messy", is_flag=True, help="Run real-world messy tests only")
@click.option("--cohort", type=click.Choice(["routine", "stress"]), default=None,
              help="Run routine workflow screens or separate stress tests")
@click.option("--full", is_flag=True, help="Run all tests (42 total)")
@click.option("--certainty", is_flag=True,
              help="Also score outputs for confident-but-wrong (earned-certainty axis)")
@click.option("--max-tokens", default=None, type=int,
              help="Override every test's max_tokens (e.g. give reasoning models "
                   "room to think). Off-spec: results are not comparable to "
                   "default-budget runs.")
def run(
    models, provider, base_url, tests, details, output, category,
    hard, agentic, adversarial, messy, full, certainty, max_tokens, cohort,
):
    """Run benchmarks against one or more models.

    Examples:
        llm-bench run phi4:14b
        llm-bench run phi4:14b --hard
        llm-bench run phi4:14b --agentic
        llm-bench run phi4:14b --adversarial --messy
        llm-bench run phi4:14b --full --details
    """
    from llm_bench.tests import (
        ADVERSARIAL_TESTS,
        AGENTIC_TESTS,
        FULL_TESTS,
        HARD_TESTS,
        MESSY_TESTS,
        ROUTINE_TESTS,
        STRESS_TESTS,
    )

    if cohort and (tests or full or hard or agentic or adversarial or messy or category):
        raise click.UsageError("--cohort cannot be combined with other test selectors")

    # Resolve tests
    if cohort:
        test_list = ROUTINE_TESTS if cohort == "routine" else STRESS_TESTS
    elif tests:
        test_list = [get_test(t.strip()) for t in tests.split(",")]
        test_list = [t for t in test_list if t]
        if not test_list:
            console.print("[red]No valid tests found for given IDs[/red]")
            sys.exit(1)
    elif full:
        test_list = FULL_TESTS
    elif any([hard, agentic, adversarial, messy]):
        test_list = []
        if hard:
            test_list += HARD_TESTS
        if agentic:
            test_list += AGENTIC_TESTS
        if adversarial:
            test_list += ADVERSARIAL_TESTS
        if messy:
            test_list += MESSY_TESTS
    elif category:
        test_list = [t for t in FULL_TESTS if t.category == category]
        if not test_list:
            console.print(f"[red]No tests in category '{category}'[/red]")
            sys.exit(1)
    else:
        test_list = ALL_TESTS

    if max_tokens:
        from dataclasses import replace as dc_replace

        test_list = [dc_replace(t, max_tokens=max_tokens) for t in test_list]
        console.print(
            f"[yellow]max_tokens override: {max_tokens} "
            f"(off-spec — not comparable to default-budget runs)[/yellow]"
        )

    console.print(f"\n[bold]llm-bench[/bold] — {len(test_list)} tests, {len(models)} model(s)\n")

    # Build model list
    model_specs = []
    for model in models:
        if model == "apple-foundationmodel" or provider == "apfel":
            p = get_provider("apfel")
            model_specs.append((p, "apple-foundationmodel"))
        elif provider == "opencode" or model.startswith("opencode/"):
            p = get_provider("opencode")
            model_specs.append((p, model))
        elif provider == "claude-cli":
            p = get_provider("claude-cli")
            model_specs.append((p, model))
        else:
            kwargs = {}
            if base_url:
                kwargs["base_url"] = base_url
            p = get_provider(provider, **kwargs)
            model_specs.append((p, model))

    # Run
    runs = asyncio.run(run_multi_model(model_specs, test_list, on_progress=display_progress))

    # Display
    display_results(runs, show_details=details)

    # Earned-certainty scoring on the FRESH run — raw_output is in memory here,
    # and revised saved files preserve it for the score-run path too.
    if certainty:
        from llm_bench.scoring.certainty_report import render_run_report
        from llm_bench.scoring.extract import score_result

        scored = []
        for r in runs:
            for res in r.results:
                rec = {
                    "test_id": res.test_id,
                    "score": res.score,
                    "passed": res.passed,
                    "raw_output": res.raw_output,
                }
                s = score_result(rec, claim_id=f"{r.provider}/{res.test_id}")
                s["test_id"] = f"{r.provider}/{res.test_id}"
                scored.append(s)
        print(render_run_report(scored, source="live run (raw_output in memory)"))

    # Save if requested
    if output:
        _save_results(runs, output, test_list)


@main.command()
@click.option("--provider", "-p", default="ollama", help="Provider to check")
@click.option("--base-url", "-u", default=None, help="Custom endpoint URL")
def models(provider, base_url):
    """List available models from a provider."""
    kwargs = {}
    if base_url:
        kwargs["base_url"] = base_url
    p = get_provider(provider, **kwargs)

    async def _list():
        available = await p.is_available()
        if not available:
            console.print(f"[red]{provider} is not available[/red]")
            return
        model_list = await p.list_models()
        console.print(f"\n[bold]{provider}[/bold] — {len(model_list)} model(s):\n")
        for m in model_list:
            console.print(f"  {m}")
        console.print()

    asyncio.run(_list())


@main.command(name="list-tests")
def list_tests():
    """List all available benchmark tests."""
    from llm_bench.tests import (
        ADVERSARIAL_TESTS,
        AGENTIC_TESTS,
        FULL_TESTS,
        HARD_TESTS,
        MESSY_TESTS,
    )

    suites = [
        ("Standard Tests", ALL_TESTS, "cyan"),
        ("Hard Mode", HARD_TESTS, "red"),
        ("Agentic Capability", AGENTIC_TESTS, "magenta"),
        ("Adversarial", ADVERSARIAL_TESTS, "yellow"),
        ("Real-World Messy", MESSY_TESTS, "green"),
    ]

    for title, tests, color in suites:
        console.print(f"\n[bold]{title}[/bold] ({len(tests)} tests)\n")
        for t in tests:
            stars = "★" * t.difficulty.value
            console.print(
                f"  [{color}]{t.id:<30}[/{color}] "
                f"{stars:<6} [{t.category}] {t.name}"
            )

    console.print(f"\n  {len(FULL_TESTS)} tests total\n")


@main.command()
@click.argument("test_id")
def show(test_id):
    """Show details of a specific test."""
    test = get_test(test_id)
    if not test:
        console.print(f"[red]Test '{test_id}' not found[/red]")
        sys.exit(1)

    console.print(f"\n[bold cyan]{test.name}[/bold cyan] ({test.id})")
    console.print(f"Category: {test.category}")
    console.print(f"Difficulty: {'★' * test.difficulty.value}")
    console.print(f"\n[bold]System prompt:[/bold]\n{test.system_prompt}")
    console.print(f"\n[bold]User prompt:[/bold]\n{test.user_prompt}")
    if test.reference_answer:
        console.print(f"\n[bold]Reference answer:[/bold]\n{test.reference_answer}")
    console.print()


@main.command()
@click.argument("models_arg", nargs=-1, required=True)
@click.option("--provider", "-p", default="ollama")
def quick(models_arg, provider):
    """Quick benchmark — runs only 3 key tests (tag extraction, code gen, instruction follow)."""
    quick_tests = [get_test(t) for t in ["tag-extraction", "code-gen", "instruction-follow"]]
    quick_tests = [t for t in quick_tests if t]

    console.print(f"\n[bold]llm-bench quick[/bold] — 3 tests, {len(models_arg)} model(s)\n")

    model_specs = []
    for model in models_arg:
        if provider == "apfel":
            p = get_provider("apfel")
            model_specs.append((p, "apple-foundationmodel"))
        else:
            p = get_provider(provider)
            model_specs.append((p, model))

    runs = asyncio.run(run_multi_model(model_specs, quick_tests, on_progress=display_progress))
    display_results(runs)


@main.command()
@click.argument("files", nargs=-1, required=True)
def compare(files):
    """Compare results from multiple benchmark JSON files.

    Examples:
        llm-bench compare results/*.json
    """
    from llm_bench.compare import compare_results

    compare_results(list(files))


@main.command(name="score-certainty")
@click.argument("corpus", required=False)
@click.option("--json", "as_json", is_flag=True,
              help="Emit raw scored JSON instead of a markdown report")
def score_certainty(corpus, as_json):
    """Score a claims corpus on the earned-certainty axis (overconfidence lint).

    A DIFFERENT layer from `run`: `run` asks "how good is the model on a task";
    this asks "did an output earn its confidence" — performed authority vs
    earned support. Absorbed from the wrong-convergence sibling repo.

    Runs on a structured claims corpus (JSONL). To score REAL benchmark runs for
    confident-but-wrong outputs, use `score-run <results.json>` or `run
    --certainty` (see docs/consolidation.md). With no path, scores the bundled
    canonical corpus.

    Examples:
        llm-bench score-certainty
        llm-bench score-certainty my_claims.jsonl
        llm-bench score-certainty --json
    """
    from llm_bench.scoring.certainty_report import (
        default_corpus_path,
        load_claims,
        render_report,
        score_corpus,
    )

    path = corpus or default_corpus_path()
    try:
        claims = load_claims(path)
    except (OSError, ValueError) as e:
        console.print(f"[red]Could not load corpus '{path}': {e}[/red]")
        sys.exit(1)

    results = score_corpus(claims)
    if as_json:
        console.print_json(json.dumps(results))
    else:
        # plain print — the report is markdown, not Rich markup
        print(render_report(results))


@main.command(name="score-run")
@click.argument("results_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True,
              help="Emit raw scored JSON instead of a markdown report")
def score_run(results_file, as_json):
    """Score a real `llm-bench run` results file for confident-but-wrong outputs.

    Closes the integration gap: maps each benchmark result onto the
    earned-certainty scorer. The HEADLINE signal is confident-but-wrong — a
    high-performed-authority output that the verifier marked wrong. That rests on
    the verifier ground truth (`passed`/`score`), the reliable axis on a run.

    NOTE on honesty: saved results files strip `raw_output` (see how `run`
    persists results). Without the text, performed authority and
    confident-but-wrong CANNOT be computed — the report says so plainly and falls
    back to the verifier verdict. To score with full fidelity, use
    `llm-bench run --certainty` (raw_output is in memory on a fresh run).

    Examples:
        llm-bench score-run results/community/ariaxhan-m4pro-24gb.json
        llm-bench score-run my_run.json --json
    """
    from llm_bench.scoring.certainty_report import render_run_report
    from llm_bench.scoring.extract import score_run_file

    try:
        scored = score_run_file(results_file)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        console.print(f"[red]Could not load results '{results_file}': {e}[/red]")
        sys.exit(1)

    if not scored:
        console.print(f"[yellow]No scorable result records found in '{results_file}'[/yellow]")
        return

    if as_json:
        console.print_json(json.dumps(scored))
    else:
        print(render_run_report(scored, source=results_file))


@main.command()
@click.option("-o", "--output", default="LEADERBOARD.md", help="Output markdown path")
def leaderboard(output):
    """Regenerate the leaderboard from tracked results/**/*.json."""
    from llm_bench.leaderboard import build

    Path(output).write_text(build(Path.cwd()))
    console.print(f"wrote {output}")


@main.command()
def weekly():
    """Scheduled run: roster in schedule/roster.json -> results/weekly/<date>.json."""
    from llm_bench.weekly import run_weekly

    path, report = run_weekly()
    console.print(f"{report['status']}: {path}")
    for r in report["runs"]:
        for f in r["failures"]:
            console.print(f"[red]FAILED {r['model']} {f['test_id']}: {f['error']}[/red]")
    for c in report["crashed_models"]:
        console.print(f"[red]CRASHED {c['model']}: {c['error']}[/red]")
    sys.exit(0 if report["status"] == "complete" else 1)


def _save_results(runs: list[BenchmarkRun], path: str, test_list=None) -> None:
    """Save auditable answers and cohort summaries alongside scores."""
    from llm_bench.tests import BENCHMARK_REVISION, cohort_for

    definitions = [asdict(t) for t in (test_list or [])]
    output = {
        "test_definitions": definitions,
        "test_fingerprint": hashlib.sha256(
            json.dumps(definitions, sort_keys=True, default=str).encode()
        ).hexdigest(),
        "temperature_requested": 0.0,
        "provider_caveat": (
            "Codex CLI uses medium reasoning; temperature/max_tokens are not enforced; "
            "CLI framing remains, so this is a harness control, not raw-API parity."
            if any(r.provider == "codex-cli" for r in runs) else None
        ),
        "benchmark_revision": BENCHMARK_REVISION,
        "pass_threshold": 1.0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "runs": [],
    }
    for run in runs:
        run_data = {
            "model": run.model,
            "provider": run.provider,
            "total_score": run.total_score,
            "total_latency_ms": run.total_latency_ms,
            "tier_equivalent": run.tier_equivalent,
            "cohorts": {
                cohort: {
                    "count": len(rows),
                    "mean_score": sum(r.score for r in rows) / len(rows),
                    "full_score_count": sum(r.score == 1.0 for r in rows),
                }
                for cohort in ("routine", "stress")
                if (rows := [r for r in run.results if cohort_for(r.test_id) == cohort])
            },
            "results": [
                {
                    "test_id": r.test_id,
                    "cohort": cohort_for(r.test_id),
                    "raw_output": r.raw_output,
                    "score": r.score,
                    "passed": r.passed,
                    "latency_ms": r.latency_ms,
                    "tokens_used": r.tokens_used,
                    "details": r.details,
                }
                for r in run.results
            ],
        }
        output["runs"].append(run_data)

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2, default=str))
    console.print(f"\n[dim]Results saved to {path}[/dim]")


if __name__ == "__main__":
    main()
