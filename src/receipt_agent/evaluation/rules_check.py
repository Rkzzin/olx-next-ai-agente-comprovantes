"""Check the 6 rules on every written row against the clean base CSVs (independent of agent/)."""
from __future__ import annotations

from pathlib import Path


def check_rules(predictions: Path, clean_base: Path, registry_path: Path) -> list[str]:
    """For each enviar: protocol exists, file is the latest via, area owns the CC, payroll only RH/Finanças.
    For every reply: no full account, no barcode, no other protocol (rule 4)."""
    raise NotImplementedError
