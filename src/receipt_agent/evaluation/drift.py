"""Data drift: a new base can fail safely (empty field, escalar) while the hit rate drops unseen. Each run
writes its counts (outputs/qualidade.json); this compares them with the case base (docs/taxas_referencia.json).

Ticket "Robustez para base nova" (item C); numbers proposed by the agent, provisional and vetoable:
  always fail   records found != clean base + discarded (records lost without a count);
                clean base CSV rows != the run's count; unrecognised TXT lines > 0
  per rate      warn above 2x the reference rate, fail above 5x, only with at least 1.000 records read
                (a small base is noise)
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

WARN_FACTOR = 2
FAIL_FACTOR = 5
MIN_RECORDS = 1_000
PAYMENT_RATES = frozenset({"pagamentos_sem_fornecedor"})  # per payment; the rest per record read


@dataclass(frozen=True)
class DriftResult:
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    table: list[tuple[str, float, float | None]] = field(default_factory=list)  # (defeito, taxa, referência)


def _rates(summary: dict) -> dict[str, float]:
    reg = summary["registros"]
    out = {}
    for name, n in summary["defeitos"].items():
        denominator = reg["pagamentos"] if name in PAYMENT_RATES else reg["lidos"]
        out[name] = n / denominator if denominator else 0.0
    return out


def check_drift(summary_path: Path, reference_path: Path, clean_base: Path) -> DriftResult:
    if not summary_path.exists():
        return DriftResult(failures=[f"{summary_path} não existe (rode `run` antes)"])
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    reg = summary["registros"]
    failures, warnings = [], []

    if reg["encontrados"] != reg["base_limpa"] + reg["descartados"]:
        failures.append(f"fechamento: {reg['encontrados']} registros encontrados != {reg['base_limpa']} na base "
                        f"limpa + {reg['descartados']} descartados")
    with open(clean_base / "comprovantes.csv", encoding="utf-8", newline="") as fh:
        written = sum(1 for _ in csv.DictReader(fh))
    if written != reg["base_limpa"]:
        failures.append(f"base limpa gravada tem {written} registros, o run contou {reg['base_limpa']}")
    if summary["linhas_nao_reconhecidas"] > 0:
        failures.append(f"{summary['linhas_nao_reconhecidas']} linhas de TXT não reconhecidas (formato novo?)")

    rates = _rates(summary)
    if not reference_path.exists():
        warnings.append(f"sem referência em {reference_path}: taxas não comparadas")
        return DriftResult(failures, warnings, [(k, v, None) for k, v in rates.items()])
    reference = _rates(json.loads(reference_path.read_text(encoding="utf-8")))
    table = []
    for name, rate in rates.items():
        ref = reference.get(name)
        table.append((name, rate, ref))
        if ref is None or reg["lidos"] < MIN_RECORDS:
            continue
        if rate > FAIL_FACTOR * ref:
            failures.append(f"{name}: {rate:.2%} passa de {FAIL_FACTOR}x a referência ({ref:.2%})")
        elif rate > WARN_FACTOR * ref:
            warnings.append(f"{name}: {rate:.2%} passa de {WARN_FACTOR}x a referência ({ref:.2%})")
    return DriftResult(failures, warnings, table)


def save_reference(summary_path: Path, reference_path: Path) -> None:
    """Freeze this run's counts as the reference (done once, on the case base; the file is versioned)."""
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    reference = {"registros": summary["registros"], "defeitos": summary["defeitos"]}
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    reference_path.write_text(json.dumps(reference, indent=2, sort_keys=True) + "\n", encoding="utf-8")
