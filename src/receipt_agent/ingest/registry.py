"""centros_de_custo.xlsx -> Registry (sheets centros_de_custo, fornecedores, solicitantes)."""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl

from receipt_agent.models import CostCenter, Registry, Requester, Supplier


def _rows(workbook, sheet: str) -> list[dict[str, object]]:
    rows = list(workbook[sheet].iter_rows(values_only=True))
    header = [str(c).strip().lower() if c is not None else "" for c in rows[0]]
    return [dict(zip(header, r)) for r in rows[1:] if r and r[0] not in (None, "")]


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def read_registry(path: Path) -> Registry:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        cost_centers = {
            _text(r["codigo"]): CostCenter(
                code=_text(r["codigo"]),
                description=_text(r["descricao"]),
                owner_area=_text(r["area_dona"]),
                restricted=_text(r["restrito"]).lower() in ("sim", "s", "true", "1"),
            )
            for r in _rows(wb, "centros_de_custo")
        }
        suppliers = tuple(
            Supplier(
                name=_text(r["razao_social"]),
                cnpj=re.sub(r"\D", "", _text(r["cnpj"])),
                default_cost_center=_text(r["centro_custo_padrao"]),
            )
            for r in _rows(wb, "fornecedores")
        )
        requesters = tuple(
            Requester(name=_text(r["nome"]), email=_text(r["email"]), area=_text(r["area"]),
                      slack_id=_text(r["id_slack"]))
            for r in _rows(wb, "solicitantes")
        )
    finally:
        wb.close()
    return Registry(cost_centers=cost_centers, suppliers=suppliers, requesters=requesters)
