"""centros_de_custo.xlsx -> Registry (sheets centros_de_custo, fornecedores, solicitantes)."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.models import Registry


def read_registry(path: Path) -> Registry:
    raise NotImplementedError
