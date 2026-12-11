"""Requests from the three channels: pedidos.csv, slack_export.json, emails/*.eml."""
from __future__ import annotations

from pathlib import Path

from receipt_agent.models import RawRequest


def read_csv_requests(path: Path) -> list[RawRequest]:
    raise NotImplementedError


def read_slack_requests(path: Path) -> list[RawRequest]:
    raise NotImplementedError


def read_email_requests(folder: Path) -> list[RawRequest]:
    """request_id = file name without .eml; declared_area = signature line (flag only)."""
    raise NotImplementedError


def read_all_requests(base: Path) -> list[RawRequest]:
    raise NotImplementedError
