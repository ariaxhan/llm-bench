# Audition: Flint 1.1 vs Inkling 2 Mini (2026-12-04)

Issue: ariaxhan/llm-bench#5. Full 42-test suite, `--full --max-tokens 4096`, Ollama 0.40.17, Apple Silicon 64 GB. Same settings as the 2026-10-01 `*-full-4096` baselines.

- Flint 1.1: `flint-1.1:latest` (40b-a2b, digest fd5e8b6be24e) -> `flint-1.1-full-4096-20261204.json`
- Inkling 2 Mini: `inkling-2-mini:latest` (26b-a5b, digest 4645c417ab0f) -> `inkling-2-mini-full-4096-20261204.json`
- Full `llm-bench compare` table: `compare-20261204.txt`

## Totals (42 tests each, local models)

| model | mean | full scores | routine (12) | stress (30) | wall time |
|---|---|---|---|---|---|
| **inkling-2-mini** | **0.87** | **32/42** | 0.88 | 0.87 | 1078 s |
| devstral-small-2:24b | 0.79 | 22/42 | | | 363 s |
| flint-1.1 | 0.77 | 29/42 | 0.82 | 0.75 | 1104 s |
| qwen3-coder:30b | 0.77 | 23/42 | | | 162 s |
| lfm2.5:8b | 0.74 | 21/42 | | | 356 s |

## By category (mean score)

| category | flint | inkling | devstral | lfm | qwen |
|---|---|---|---|---|---|
| code | 0.75 | **1.00** | 0.76 | 0.35 | 0.76 |
| agentic | 0.71 | 0.80 | **0.83** | 0.76 | 0.71 |
| classification | 0.43 | 0.68 | **0.93** | 0.73 | **0.93** |
| compliance | 0.67 | **0.79** | 0.70 | 0.67 | 0.49 |
| reasoning | 0.77 | **0.85** | 0.74 | 0.81 | 0.81 |
| extraction | 0.92 | **0.96** | 0.87 | 0.81 | 0.91 |
| creative | 1.00 | 1.00 | 0.50 | 0.67 | 0.46 |
| compression / generation | 1.00 | 1.00 | 1.00 | 0.88-1.00 | 1.00 |

## Coder-relevant tests

| test | flint | inkling | devstral | lfm | qwen |
|---|---|---|---|---|---|
| code-gen | 0.00 | 1.00 | 0.20 | 0.20 | 0.20 |
| bug-detection | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 |
| messy-mixed-lang-code | 1.00 | 1.00 | 0.85 | 1.00 | 0.85 |
| agentic-tool-planning | 0.40 | 0.40 | 1.00 | 0.80 | 1.00 |
| hard-schema-transform | 1.00 | 1.00 | 0.83 | 1.00 | 0.83 |

## Frontier controls

No full 42-test run exists for codex or opus. On the overlapping tests only: gpt-6.1-sol (codex) instruction-follow 1.00 (both auditions 1.00); claude-opus-4-7 hard-noisy-extract 1.00 (both 1.00), hard-schema-transform 0.60 (both 1.00). Too few tests for a ranking.

## Not run / reruns

- Every test ran on both models; none are missing.
- Inkling: 15 tests (agentic-info-triage, all 8 adv-*, all 7 messy-*) first came back as runner errors (empty error, 0 ms) after the Ollama inkling runner hung. Restarted `com.aria.ollama-serve`, reran only those 15 with identical settings, merged into the main file (`rerun_note` field). Raw rerun: `inkling-2-mini-rerun15-4096-20261204.json`.

## Workhorse-coder verdict: Inkling 2 Mini

- Highest mean (0.87 vs next-best 0.79) and most full scores (32/42).
- Only local model to pass code-gen (1.00; every other model 0.00-0.20), and a perfect code category score.
- Flint 1.1 does not beat the existing roster: 0.77 mean ties qwen3-coder at about 7x the wall time, and it fails code-gen (0.00) and classification (0.43).
- Inkling caveats: slow (about 3x devstral, 7x qwen3-coder) and weak on agentic-tool-planning (0.40, where devstral/qwen get 1.00). Keep devstral for tool-planning-heavy agent loops; use qwen3-coder when latency matters most.
- One run per model. Treat score gaps under about 0.05 as noise.
