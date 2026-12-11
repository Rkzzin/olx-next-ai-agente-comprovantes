"""The `run` command, from the raw base to predicoes.csv, in this order:

 1. registry      ingest.registry.read_registry
 2. receipts      ingest.{xml,txt,xlsx}_receipts -> RawReceipt + Discard (QualityLog counts both)
 3. clean         cleaning.receipts.clean_receipt -> Receipt; cleaning.payments.group_payments -> Payment
 4. requests      ingest.requests.read_all -> RawRequest; cleaning.requests.clean_request -> Request
 5. clean base    cleaning.clean_base.write_clean_base (recreated from scratch every run)
 6. report        cleaning.quality_report.write_quality_report
 7. index         agent.index.PaymentIndex(payments)
 8. per request   agent.extract.extract_fields -> [agent.llm_fallback if enabled and nothing found]
                  -> agent.matcher.find_candidates -> agent.policy.decide
                  -> agent.output.to_row (uses agent.wording) -> agent.second_lock.recheck
                  (if demoted: to_row again, now as escalar)
 9. write         agent.output: outputs/predicoes.csv (7.800), outputs/predicoes_treino.csv (200),
                  outputs/fila_revisao.csv, outputs/run_summary.json
10. evaluate      evaluation.gate.evaluate (prints; `run` does not fail on the gate, `evaluate` does)
"""
from __future__ import annotations

from dataclasses import dataclass

from receipt_agent.config import Paths
from receipt_agent.models import Decision


@dataclass(frozen=True)
class RunResult:
    decisions: tuple[Decision, ...]
    demoted: int  # SENDs the second lock refused (expected 0)
    llm_calls: int


def run(paths: Paths, llm_fallback: bool = False) -> RunResult:
    """Execute steps 1-9 and return the decisions. Pure orchestration: no rule lives here."""
    raise NotImplementedError
