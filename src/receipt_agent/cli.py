"""Command line: `python -m receipt_agent run [--llm-fallback]` and `python -m receipt_agent evaluate`."""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from receipt_agent.config import Paths

EXIT_NOT_BUILT = 2  # a stage the current build does not have yet


def build_parser() -> argparse.ArgumentParser:
    """Two subcommands. `run`: --base DIR (default data/base_candidato), --llm-fallback (off by default).
    `evaluate`: reads only the written files, never calls the engine (except the injection check)."""
    parser = argparse.ArgumentParser(prog="python -m receipt_agent",
                                     description="Agente de pedidos de comprovante (case Next AI).")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="lê a base, gera a base limpa, o relatório de qualidade e as predições")
    run.add_argument("--base", type=Path, default=Paths().base, help="pasta da base (padrão: data/base_candidato)")
    run.add_argument("--llm-fallback", action="store_true",
                     help="usa claude -p como reserva de extração (desligado na entrega)")
    sub.add_parser("evaluate", help="confere os arquivos gerados; sai com 1 se o gate falhar")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Dispatch to pipeline.run or evaluation.gate.evaluate. Returns the process exit code
    (evaluate: 1 when the gate fails)."""
    args = build_parser().parse_args(argv)
    if args.command == "run":
        from receipt_agent import pipeline

        paths = replace(Paths(), base=args.base)
        if not (paths.base / "centros_de_custo.xlsx").exists():
            print(f"Base não encontrada em {paths.base}/ (veja o README: onde colocar a base).", file=sys.stderr)
            return 1
        try:
            pipeline.run(paths, llm_fallback=args.llm_fallback)
        except NotImplementedError as exc:
            print(f"Base limpa em {paths.clean_base}/ e relatório em {paths.quality_report} gerados. "
                  f"Ainda não construído: {exc}", file=sys.stderr)
            return EXIT_NOT_BUILT
        return 0
    from receipt_agent.evaluation import gate

    try:
        return gate.evaluate(Paths())
    except NotImplementedError as exc:
        print(f"Ainda não construído: {exc}", file=sys.stderr)
        return EXIT_NOT_BUILT
