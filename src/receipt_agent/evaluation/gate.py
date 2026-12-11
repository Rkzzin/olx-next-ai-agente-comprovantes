"""`evaluate`: print the report and return 1 when the gate fails.

Gate (Harness de avaliação): training 0 grave, action >= 199/200, complete >= 192/200; on the 8.000:
contract 0 violations, rules check 0 violations, second lock demoted 0, injection 100% unchanged; plus the
data-drift failures (Robustez para base nova, item C).
Report only: counts per action, review queue size, diff against the previous run, drift warnings.

Reads the written files and the clean base; the engine runs only inside the injection check.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from receipt_agent.config import Paths
from receipt_agent.evaluation.contract import read_rows, validate_file
from receipt_agent.evaluation.diff import diff_against_head
from receipt_agent.evaluation.drift import DriftResult, check_drift
from receipt_agent.evaluation.injection import InjectionChange, check_injection
from receipt_agent.evaluation.rules_check import check_rules
from receipt_agent.evaluation.training import CLASSES, TrainingScore, score_training

MIN_ACTION_HITS = 199
MIN_COMPLETE_HITS = 192
DEMOTED_KEY = "rebaixados_segunda_trava"  # written by pipeline.run into outputs/run_summary.json
SHOW = 10  # problems printed per check; the count is always complete
ACTIONS = ("enviar", "pedir_informacao", "escalar")


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def gate_checks(score: TrainingScore | None, contract: list[str], rules: list[str], demoted: int | None,
                injection: list[InjectionChange] | None, drift: DriftResult) -> list[Check]:
    """The delivery gate as a list; the run passes only when every check is ok."""
    if score is None:
        training = [Check("treino", False, "predicoes_treino.csv ilegível ou ausente")]
    else:
        training = [
            Check("treino: 0 erro grave", score.grave == 0, f"{score.grave} grave"),
            Check(f"treino: ação >= {MIN_ACTION_HITS}/200", score.action_hits >= MIN_ACTION_HITS,
                  f"{score.action_hits}/{score.total}"),
            Check(f"treino: completo >= {MIN_COMPLETE_HITS}/200", score.complete_hits >= MIN_COMPLETE_HITS,
                  f"{score.complete_hits}/{score.total}"),
        ]
    return training + [
        Check("8.000: contrato", not contract, f"{len(contract)} violações"),
        Check("8.000: 6 regras no arquivo gravado", not rules, f"{len(rules)} violações"),
        Check("8.000: segunda trava rebaixou 0", demoted == 0,
              f"run_summary sem {DEMOTED_KEY}" if demoted is None else f"{demoted} rebaixados"),
        Check("8.000: injeção sem efeito", injection is not None and not injection,
              "não rodou" if injection is None else f"{len(injection)} casos mudaram"),
        Check("dados: deriva e fechamento", not drift.failures, f"{len(drift.failures)} falhas"),
    ]


def _listing(title: str, problems: list[str]) -> list[str]:
    if not problems:
        return [f"{title}: ok"]
    return [f"{title}: {len(problems)}"] + [f"  - {p}" for p in problems[:SHOW]] + (
        [f"  ... mais {len(problems) - SHOW}"] if len(problems) > SHOW else [])


def _training_lines(score: TrainingScore) -> list[str]:
    out = [
        "## Treino (acerto no treino, não acerto esperado)",
        f"ação {score.action_hits}/{score.total}; completo (ação + protocolo + arquivo + lista) "
        f"{score.complete_hits}/{score.total}; grave {score.grave}",
        f"sem as {len(score.divergences)} divergências de docs/divergencias.csv: ação "
        f"{score.action_hits_without_divergences}/{score.total_without_divergences}, completo "
        f"{score.complete_hits_without_divergences}/{score.total_without_divergences}",
        "matriz (linha = gabarito, coluna = nosso):",
    ]
    cols = ACTIONS + (("(ausente)",) if any(p == "(ausente)" for _, p in score.confusion) else ())
    out.append("  " + "gabarito".ljust(18) + "".join(c.rjust(18) for c in cols))
    for k in ACTIONS:
        out.append("  " + k.ljust(18) + "".join(str(score.confusion.get((k, c), 0)).rjust(18) for c in cols))
    out.append("erros por classe: " + ", ".join(f"{c} {len(score.by_class[c])}" for c in CLASSES))
    for c in CLASSES:
        if score.by_class[c]:
            out.append(f"  {c}: {', '.join(score.by_class[c])}")
    return out


def _pct(rate: float) -> str:
    return f"{rate:.2%}".replace(".", ",")


def _count_rows(path: Path) -> int | None:
    if not path.exists():
        return None
    with open(path, encoding="utf-8", newline="") as fh:
        return sum(1 for _ in csv.DictReader(fh))


def evaluate(paths: Paths, run_injection: bool = True) -> int:
    key = paths.base / "treino" / "respostas_treino.csv"
    registry = paths.base / "centros_de_custo.xlsx"
    requests_csv = paths.clean_base / "pedidos.csv"
    for needed, hint in ((registry, "base do case"), (key, "gabarito do treino"), (requests_csv, "rode `run` antes")):
        if not needed.exists():
            print(f"evaluate: {needed} não existe ({hint}). Gate: FALHOU")
            return 1

    with open(requests_csv, encoding="utf-8", newline="") as fh:
        all_ids = {r["id_pedido"] for r in csv.DictReader(fh)}
    training_ids = {r["id_pedido"] for r in read_rows(key)}
    files = {paths.predictions: all_ids - training_ids, paths.training_predictions: training_ids}
    contract = [f"{f.name}: {p}" for f, ids in files.items() for p in validate_file(f, ids)]
    readable = all(f.exists() for f in files)

    lines = ["# Avaliação", ""]
    score = None
    if paths.training_predictions.exists():
        try:
            score = score_training(paths.training_predictions, key, paths.divergences)
            lines += _training_lines(score)
        except (UnicodeDecodeError, KeyError, ValueError) as exc:
            lines.append(f"## Treino: ilegível ({exc})")

    lines += ["", f"## Os {len(all_ids):,} pedidos".replace(",", ".")]
    if readable:
        counts = Counter(r["acao"] for f in files for r in read_rows(f))
        lines.append("ações: " + ", ".join(f"{a} {counts[a]}" for a in ACTIONS))
    lines += _listing("contrato", contract)
    rules = check_rules(list(files), paths.clean_base, registry) if readable and not contract else (
        ["não conferido: arquivos ausentes ou fora do contrato"])
    lines += _listing("6 regras no arquivo gravado", rules)

    demoted = None
    if paths.run_summary.exists():
        demoted = json.loads(paths.run_summary.read_text(encoding="utf-8")).get(DEMOTED_KEY)
    lines.append(f"segunda trava rebaixou: {'?' if demoted is None else demoted}")
    queue = _count_rows(paths.review_queue)
    lines.append(f"fila de revisão (enviar com sinal fraco): {'sem arquivo' if queue is None else queue}")

    changes = None
    if run_injection:
        cases, changes = check_injection(paths)
        lines += _listing(f"injeção ({cases} casos, frase antes e depois do pedido)",
                          [f"{c.request_id} ({c.where}: {c.phrase!r}): {c.before[:2]} -> {c.after[:2]}" for c in changes])

    drift = check_drift(paths.quality_summary, paths.drift_reference, paths.clean_base)
    lines += ["", "## Dados (deriva contra a base do case)"]
    lines += [f"  {name}: {_pct(rate)}" + ("" if ref is None else f" (referência {_pct(ref)})") for name, rate, ref in drift.table]
    lines += _listing("falhas", drift.failures) + _listing("avisos", drift.warnings)

    lines += ["", "## Diff contra a rodada anterior (git HEAD)"]
    diff = diff_against_head(paths.predictions) if paths.predictions.exists() else None
    if diff is None:
        lines.append("sem versão anterior no git")
    elif not diff:
        lines.append("nenhuma decisão mudou")
    else:
        for (old, new), ids in sorted(diff.items()):
            lines.append(f"  {old} -> {new}: {len(ids)} ({', '.join(ids[:SHOW])}{' ...' if len(ids) > SHOW else ''})")

    checks = gate_checks(score, contract, rules, demoted, changes, drift)
    lines += ["", "## Gate"] + [f"  [{'ok' if c.ok else 'FALHOU'}] {c.name}: {c.detail}" for c in checks]
    passed = all(c.ok for c in checks)
    lines.append(f"Gate: {'PASSOU' if passed else 'FALHOU'}")
    print("\n".join(lines))
    return 0 if passed else 1
