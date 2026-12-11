"""Write outputs/base_limpa/comprovantes.csv and pedidos.csv (gitignored). Output for audit, never a source:
nothing reads these files back during a run."""
from __future__ import annotations

import csv
import shutil
from pathlib import Path

from receipt_agent.models import Receipt, Request

RECEIPT_COLUMNS = ("protocolo", "data", "valor", "favorecido", "cnpj", "centro_custo", "forma",
                   "conta", "codigo_barras", "via", "arquivo", "aba", "linha", "layout", "flags")
REQUEST_COLUMNS = ("id_pedido", "canal", "solicitante", "area_cadastro", "data_pedido", "texto", "flags")


def _flags(flags) -> str:
    return ";".join(sorted((str(f) for f in flags), key=lambda f: (len(f), f)))


def _cell(value) -> str:
    return "" if value is None else str(value)


def write_clean_base(receipts: list[Receipt], requests: list[Request], folder: Path) -> None:
    """Deletes and recreates the folder. flags column: codes joined by ';' (e.g. D12;D14)."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    with open(folder / "comprovantes.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(RECEIPT_COLUMNS)
        for r in receipts:
            w.writerow([r.protocol, _cell(r.date and r.date.isoformat()), _cell(r.amount), r.payee_name,
                        _cell(r.cnpj), _cell(r.cost_center), _cell(r.payment_method), _cell(r.account),
                        _cell(r.barcode), r.via, r.source.file, _cell(r.source.sheet), _cell(r.source.line),
                        r.layout, _flags(r.flags)])
    with open(folder / "pedidos.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(REQUEST_COLUMNS)
        for q in requests:
            w.writerow([q.request_id, q.channel, q.requester.name if q.requester else "",
                        q.requester.area if q.requester else "", q.sent_on.isoformat(), q.text, _flags(q.flags)])
