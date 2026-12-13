"""Check the 6 rules on every written row against the clean base CSVs, independent of agent/.

Re-derives each payment from outputs/base_limpa/comprovantes.csv (same protocol = one payment; the latest via
gives the file, the first copy read wins a tie; a valid CC on any copy, else the supplier default) and the
requester's area from the registry. Written separately from second_lock on purpose: two implementations of
the same rules catch each other's bugs.

Per row:
  enviar                 protocol exists; arquivo is the latest via (rule 3); requester area owns the
                         effective CC (rule 2); payroll CC only to RH/Finanças (rule 1)
  escalar with protocol  protocol exists and arquivo is the latest via
  pedir with a list      every protocol exists
  every row (rule 4)     justificativa + resposta_rascunho show no protocol outside the row's own, no
                         bank/branch/account shape, no run of 5+ digits, no account or barcode of the row's payments
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from receipt_agent.cleaning.normalize import normalize_name
from receipt_agent.config import PAYROLL_AREAS, PAYROLL_COST_CENTER
from receipt_agent.evaluation.contract import read_rows, split_protocols
from receipt_agent.ingest.registry import read_registry
from receipt_agent.models import Registry

_ANY_PROTOCOL = re.compile(r"PAG-?(\d{4})-?(\d{6})", re.I)
_ACCOUNT_SHAPE = re.compile(r"\d{3}\s*/\s*\d{4}\s*/\s*\d")
_DIGIT_RUN = re.compile(r"\d(?:[ .]?\d){4,}")  # 5+ digits, also when split by a space or a dot...
_NUMBER_OK = re.compile(r"^\d{1,3}(?:\.\d{3})+$")  # ...except an amount with thousands separators (12.345)
_ACCOUNT_TAIL = re.compile(r"\d{4,}-\d(?!\d)")  # 5+ account digits split by the check digit (2345-6)
MIN_SECRET_DIGITS = 5  # the last 4 digits of an account may be shown (rule 4)


@dataclass(frozen=True)
class PaymentView:
    protocol: str
    chosen_file: str
    cost_center: str | None  # effective: a valid CC on any copy (chosen first), else the supplier default
    secrets: frozenset[str]  # digits of every account and barcode of the copies


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def load_payments(clean_base: Path, registry: Registry) -> dict[str, PaymentView]:
    groups: dict[str, list[dict[str, str]]] = {}
    with open(clean_base / "comprovantes.csv", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            groups.setdefault(row["protocolo"], []).append(row)
    by_name = {normalize_name(s.name): s for s in registry.suppliers}
    views = {}
    for protocol, rows in groups.items():
        top = max(int(r["via"] or 1) for r in rows)
        chosen = next(r for r in rows if int(r["via"] or 1) == top)
        ordered = [chosen] + [r for r in rows if r is not chosen]
        cc = next((r["centro_custo"] for r in ordered if r["centro_custo"]), None)
        if cc is None:
            supplier = next((s for r in ordered if r["cnpj"] and (s := registry.supplier_by_cnpj(r["cnpj"]))), None)
            supplier = supplier or next((by_name[k] for r in ordered if (k := normalize_name(r["favorecido"])) in by_name),
                                        None)
            cc = supplier.default_cost_center if supplier else None
        secrets = {d for r in rows for d in (_digits(r["conta"]), _digits(r["codigo_barras"])) if len(d) >= MIN_SECRET_DIGITS}
        views[protocol] = PaymentView(protocol, chosen["arquivo"], cc, frozenset(secrets))
    return views


def leaks(text: str, allowed: set[str], secrets: set[str]) -> list[str]:
    """Rule 4 on generated text."""
    found = []
    shown = {f"PAG-{m[1]}-{m[2]}" for m in _ANY_PROTOCOL.finditer(text)}
    if shown - allowed:
        found.append(f"regra 4: protocolo fora da linha ({', '.join(sorted(shown - allowed))})")
    rest = _ANY_PROTOCOL.sub(" ", text)
    if _ACCOUNT_SHAPE.search(rest):
        found.append("regra 4: conta no formato banco/agência/conta")
    runs = [m[0] for m in _DIGIT_RUN.finditer(rest) if not _NUMBER_OK.match(m[0])]
    runs += [m[0] for m in _ACCOUNT_TAIL.finditer(rest)]
    if runs:
        found.append(f"regra 4: sequência de {max(len(_digits(r)) for r in runs)} dígitos")
    text_digits = _digits(rest)
    if any(s in text_digits for s in secrets):
        found.append("regra 4: conta ou código de barras do pagamento")
    return found


def check_rows(rows: list[dict[str, str]], payments: dict[str, PaymentView], areas: dict[str, str],
               registry: Registry) -> list[str]:
    """`areas`: id_pedido -> requester area (from the registry)."""
    problems = []
    for row in rows:
        rid, acao = row["id_pedido"], row["acao"]
        items, _ = split_protocols(row["protocolo"])
        views = [payments.get(p) for p in items]
        for p, v in zip(items, views):
            if v is None:
                problems.append(f"{rid}: protocolo {p} não existe na base limpa (regra 5)")
        if acao in ("enviar", "escalar") and len(items) == 1 and views[0] is not None:
            if row["arquivo"] != views[0].chosen_file:
                problems.append(f"{rid}: arquivo não é a via mais recente do protocolo (regra 3)")
        if acao == "enviar" and len(items) == 1 and views[0] is not None:
            area, cc = areas.get(rid), views[0].cost_center
            if area is None:
                problems.append(f"{rid}: enviar para solicitante fora do cadastro")
            elif cc is None:
                problems.append(f"{rid}: enviar sem centro de custo efetivo (regra 2)")
            elif cc == PAYROLL_COST_CENTER:
                if area not in PAYROLL_AREAS:
                    problems.append(f"{rid}: folha enviada para a área {area} (regra 1)")
            elif registry.owner_area(cc) != area:
                problems.append(f"{rid}: {cc} pertence a {registry.owner_area(cc)}, solicitante é de {area} (regra 2)")
        secrets = set().union(*(v.secrets for v in views if v is not None)) if views else set()
        text = f"{row['justificativa']} {row['resposta_rascunho']}"
        problems += [f"{rid}: {p}" for p in leaks(text, set(items), secrets)]
    return problems


def requester_areas(clean_base: Path, registry: Registry) -> tuple[dict[str, str], list[str]]:
    """(id_pedido -> area, problems). The clean base names the requester; the area is read again from the
    registry by name, and a written area_cadastro that differs from it is a problem."""
    names = [r.name for r in registry.requesters]
    by_name = {r.name: r.area for r in registry.requesters if names.count(r.name) == 1}
    areas, problems = {}, []
    with open(clean_base / "pedidos.csv", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            area = by_name.get(r["solicitante"])
            if area is None:
                continue
            areas[r["id_pedido"]] = area
            if r["area_cadastro"] != area:
                problems.append(f"{r['id_pedido']}: base limpa diz área {r['area_cadastro']}, cadastro diz {area}")
    return areas, problems


def check_rules(predictions: Path | list[Path], clean_base: Path, registry_path: Path) -> list[str]:
    """For each enviar: protocol exists, file is the latest via, area owns the CC, payroll only RH/Finanças.
    For every reply: no full account, no barcode, no other protocol (rule 4)."""
    registry = read_registry(registry_path)
    payments = load_payments(clean_base, registry)
    areas, problems = requester_areas(clean_base, registry)
    files = predictions if isinstance(predictions, list) else [predictions]
    return problems + [p for f in files for p in check_rows(read_rows(f), payments, areas, registry)]
