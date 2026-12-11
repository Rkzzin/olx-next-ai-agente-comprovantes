"""Write outputs/base_limpa/comprovantes.csv and pedidos.csv (gitignored). Output for audit, never a source:
nothing reads these files back during a run."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.models import Receipt, Request

RECEIPT_COLUMNS = ("protocolo", "data", "valor", "favorecido", "cnpj", "centro_custo", "forma",
                   "conta", "codigo_barras", "via", "arquivo", "aba", "linha", "layout", "flags")
REQUEST_COLUMNS = ("id_pedido", "canal", "solicitante", "area_cadastro", "data_pedido", "texto", "flags")


def write_clean_base(receipts: list[Receipt], requests: list[Request], folder: Path) -> None:
    """Deletes and recreates the folder. flags column: codes joined by ';' (e.g. D12;D14)."""
    raise NotImplementedError
