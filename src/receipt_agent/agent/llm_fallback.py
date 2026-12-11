"""Extraction fallback (glossary: reserva de extração), off by default (--llm-fallback).

Only for requests where the parser found neither a supplier nor payroll. Sends the request text to
`claude -p` (one batched call, prompt via stdin) and gets back only a supplier span, which goes through
suppliers.match_supplier like any parser output. The LLM never sees receipts and never decides.
"""
from __future__ import annotations

from dataclasses import dataclass

from receipt_agent.models import Request


@dataclass(frozen=True)
class FallbackResult:
    spans: dict[str, str]  # request_id -> supplier span ("" when the LLM found none)
    cost_usd: float  # total_cost_usd from claude -p --output-format json
    seconds: float


def extract_supplier_spans(requests: list[Request], model: str = "haiku") -> FallbackResult:
    raise NotImplementedError
