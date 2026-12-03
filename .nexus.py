"""Runner workspace for ariaxhan/llm-bench (interface: nexus-office runner/workspace.py)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = 'llm-bench'
TITLE = 'llm-bench'
REPOS = ('ariaxhan/llm-bench',)
INTAKE = ['ariaxhan/llm-bench']
LANES = 2
PROMPT = ('llm-bench: benchmark local and hosted LLMs with practical workflow tests and measured frontier controls. 42 tests that mirror real work, each with a programmatic verifier. No LLM-as-judge. Read README.md and AGENTS.md first. No em dashes.')


def checkout(repo):
    return ROOT


def prompt(task, body):
    return PROMPT
