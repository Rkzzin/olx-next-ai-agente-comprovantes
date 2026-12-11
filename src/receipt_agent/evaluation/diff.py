"""Decisions that changed against the last committed predicoes.csv (`git show HEAD:outputs/predicoes.csv`).

Ticket "Harness de avaliação", item 4 (overfitting): every run prints what moved, so a rule written for one
training id cannot change hundreds of the 7.800 without anyone seeing it.
"""
from __future__ import annotations

import csv
import io
import subprocess
from pathlib import Path

from receipt_agent.evaluation.contract import read_rows

NONE = "(nenhuma)"


def _committed(path: Path) -> str | None:
    path = path.resolve()
    try:
        top = subprocess.run(["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        rel = path.relative_to(Path(top).resolve()).as_posix()
        shown = subprocess.run(["git", "-C", top, "show", f"HEAD:{rel}"], capture_output=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        return None
    return shown.decode("utf-8")


def diff_rows(old: list[dict[str, str]], new: list[dict[str, str]]) -> dict[tuple[str, str], list[str]]:
    """(old action, new action) -> ids whose action, protocol or file changed. A pair with the same action
    twice means the protocol or file moved. Rows only on one side pair with '(nenhuma)'."""
    before = {r["id_pedido"]: r for r in old}
    after = {r["id_pedido"]: r for r in new}
    changed: dict[tuple[str, str], list[str]] = {}
    for rid in sorted(before.keys() | after.keys()):
        a, b = before.get(rid), after.get(rid)
        key = lambda r: (r["acao"], r["protocolo"], r["arquivo"]) if r else None  # noqa: E731
        if key(a) != key(b):
            changed.setdefault((a["acao"] if a else NONE, b["acao"] if b else NONE), []).append(rid)
    return changed


def diff_against_head(predictions: Path) -> dict[tuple[str, str], list[str]] | None:
    """(old action, new action) -> ids. None when there is no committed version yet (first run, no git)."""
    committed = _committed(predictions)
    if committed is None:
        return None
    old = list(csv.DictReader(io.StringIO(committed.removeprefix("\ufeff"), newline="")))
    return diff_rows(old, read_rows(predictions))
