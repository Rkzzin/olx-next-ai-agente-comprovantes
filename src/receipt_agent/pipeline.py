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

Steps 1-6 live in `prepare` (build "higienização"), steps 7-8 in `decide_all` (build "leitura do pedido,
matcher, motor de regras e segunda trava"); text, writing and evaluate come with the next builds.
"""
from __future__ import annotations

from dataclasses import dataclass

from receipt_agent.agent.extract import extract_fields
from receipt_agent.agent.index import PaymentIndex
from receipt_agent.agent.matcher import find_candidates
from receipt_agent.agent.policy import decide
from receipt_agent.agent.second_lock import recheck
from receipt_agent.cleaning import requests as clean_requests
from receipt_agent.cleaning.clean_base import write_clean_base
from receipt_agent.cleaning.payments import group_payments
from receipt_agent.cleaning.quality_report import write_quality_report
from receipt_agent.cleaning.receipts import clean_receipt
from receipt_agent.config import Paths
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.ingest.receipts import SOURCES, read_all_receipts
from receipt_agent.ingest.registry import read_registry
from receipt_agent.ingest.requests import read_all_requests
from receipt_agent.models import Decision, Flag, Payment, Receipt, Registry, Request


@dataclass(frozen=True)
class RunResult:
    decisions: tuple[Decision, ...]
    demoted: int  # SENDs the second lock refused (expected 0)
    llm_calls: int


@dataclass(frozen=True)
class CleanStage:
    """Everything steps 1-6 produce; the agent reads only this, never the files written."""

    registry: Registry
    receipts: tuple[Receipt, ...]
    payments: dict[str, Payment]
    requests: tuple[Request, ...]
    log: QualityLog
    totals: dict[str, int]


def prepare(paths: Paths) -> CleanStage:
    """Steps 1-6: read, clean, group, write the clean base and the quality report."""
    registry = read_registry(paths.base / "centros_de_custo.xlsx")
    log = QualityLog()
    raw_receipts = read_all_receipts(paths.base, log)
    discarded_reading = sum(d.flag != Flag.TOTAL_LINE for d in log.discards)
    receipts = [r for raw in raw_receipts if (r := clean_receipt(raw, registry, log)) is not None]
    payments = group_payments(receipts, registry, log)
    requests = [clean_requests.clean_request(raw, registry) for raw in read_all_requests(paths.base)]

    write_clean_base(receipts, requests, paths.clean_base)
    n_files = sum(len(list((paths.base / "comprovantes" / folder).glob(pattern))) for folder, pattern, _ in SOURCES)
    totals = {
        "arquivos_comprovantes": n_files,
        "registros_encontrados": len(raw_receipts) + discarded_reading,
        "registros_lidos": len(raw_receipts),
        "registros_xml_registro_a_registro": sum(n for (_, kind), n in log.files.items() if kind == "recuperados"),
        "registros_recuperados_d1": sum(Flag.XML_RECOVERED in r.flags for r in raw_receipts),
        "linhas_total": sum(d.flag == Flag.TOTAL_LINE for d in log.discards),
        "descartados": sum(d.flag != Flag.TOTAL_LINE for d in log.discards),
        "registros_base_limpa": len(receipts),
        "pagamentos": len(payments),
        "pagamentos_com_copias": sum(len(p.receipts) > 1 for p in payments.values()),
        "pagamentos_sem_fornecedor": sum(p.supplier is None for p in payments.values()),
        "pagamentos_sem_centro_custo": sum(p.effective_cost_center is None for p in payments.values()),
        "pedidos": len(requests),
        "pedidos_solicitante_fora_cadastro": sum(clean_requests.FLAG_UNKNOWN_REQUESTER in q.flags for q in requests),
        "pedidos_area_declarada_diverge": sum(clean_requests.FLAG_DECLARED_AREA_DIFFERS in q.flags for q in requests),
    }
    write_quality_report(log, totals, paths.quality_report)
    return CleanStage(registry=registry, receipts=tuple(receipts), payments=payments, requests=tuple(requests),
                      log=log, totals=totals)


def decide_all(stage: CleanStage) -> RunResult:
    """Steps 7-8 without the text: index, then per request extract -> candidates -> policy -> second lock.
    The lock sees only the decision here (row=None); the text check joins when wording/output exist.
    The LLM fallback comes with the build "Resposta, predicoes.csv, fila de revisão e reserva claude -p"."""
    index = PaymentIndex(stage.payments)
    decisions = []
    for request in stage.requests:
        fields = extract_fields(request, stage.registry)
        decision = decide(request, fields, find_candidates(fields, index), stage.registry)
        decisions.append(recheck(decision, None, request, index, stage.registry))
    return RunResult(decisions=tuple(decisions), demoted=sum(d.demoted for d in decisions), llm_calls=0)


def run(paths: Paths, llm_fallback: bool = False) -> RunResult:
    """Execute steps 1-9 and return the decisions. Pure orchestration: no rule lives here."""
    decide_all(prepare(paths))
    raise NotImplementedError("etapa 9 (texto e escrita do predicoes.csv) entra no build \"Resposta, "
                              "predicoes.csv, fila de revisão e reserva claude -p\"")
