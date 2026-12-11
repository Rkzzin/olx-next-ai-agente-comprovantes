"""Command line: `python -m receipt_agent run [--llm-fallback]` and `python -m receipt_agent evaluate`."""
from __future__ import annotations

import argparse

from receipt_agent.config import Paths


def build_parser() -> argparse.ArgumentParser:
    """Two subcommands. `run`: --base DIR (default data/base_candidato), --llm-fallback (off by default).
    `evaluate`: reads only the written files, never calls the engine (except the injection check)."""
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    """Dispatch to pipeline.run or evaluation.gate.evaluate. Returns the process exit code
    (evaluate: 1 when the gate fails)."""
    raise NotImplementedError
