"""The `run` command, from the raw base to predicoes.csv, in this order:

 1. registry      ingest.registry.read_registry
 2. receipts      ingest.{xml,txt,xlsx}_receipts -> RawReceipt + Discard (QualityLog counts both)
 3. requests      ingest.requests.read_all -> RawRequest; cleaning.requests.clean_request -> Request
                  (read first: the latest request ends the DateWindow of plausible payment dates)
 4. clean         cleaning.receipts.clean_receipt -> Receipt; cleaning.payments.group_payments -> Payment
 5. clean base    cleaning.clean_base.write_clean_base (recreated from scratch every run)
 6. report        cleaning.quality_report.write_quality_report
 7. index         agent.index.PaymentIndex(payments, date_window)
 8. per request   agent.extract.extract_fields -> [agent.llm_fallback if enabled and nothing found]
                  -> agent.matcher.find_candidates -> agent.policy.decide
                  -> agent.output.to_row (uses agent.wording) -> agent.second_lock.recheck
                  (if demoted: to_row again, now as escalar)
 9. write         agent.output: outputs/predicoes.csv (7.800), outputs/predicoes_treino.csv (200),
                  outputs/fila_revisao.csv, outputs/run_summary.json
10. evaluate      evaluation.gate.evaluate (prints; `run` does not fail on the gate, `evaluate` does)

Steps 1-6 live in `prepare`, steps 7-8 in `decide_all`, step 9 in `run`; step 10 is the `evaluate` command.
outputs/predicoes.csv gets the requests without a training answer; the 200 with one go to
predicoes_treino.csv (only the id column of the training file is read here).
"""
from __future__ import annotations

import csv
import datetime as dt
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace

from receipt_agent.agent.extract import extract_fields
from receipt_agent.agent.index import PaymentIndex
from receipt_agent.agent.llm_fallback import FallbackResult, extract_supplier_spans
from receipt_agent.agent.matcher import find_candidates
from receipt_agent.agent.output import to_row, write_predictions, write_review_queue, write_run_summary
from receipt_agent.agent.policy import decide
from receipt_agent.agent.second_lock import recheck
from receipt_agent.agent.suppliers import match_supplier
from receipt_agent.cleaning import requests as clean_requests
from receipt_agent.cleaning.clean_base import write_clean_base
from receipt_agent.cleaning.payments import group_payments
from receipt_agent.cleaning.quality_report import write_quality_report, write_quality_summary
from receipt_agent.cleaning.receipts import clean_receipt
from receipt_agent.config import DATE_WINDOW_YEARS, Paths
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.ingest.receipts import SOURCES, read_all_receipts
from receipt_agent.ingest.registry import read_registry
from receipt_agent.ingest.requests import read_all_requests
from receipt_agent.models import (Action, DateWindow, Decision, Flag, MatchKind, Payment, PredictionRow, Receipt, Registry, Request,
                                  RequestFields)


@dataclass(frozen=True)
class RunResult:
    decisions: tuple[Decision, ...]
    demoted: int  # SENDs the second lock refused (expected 0)
    llm_calls: int
    rows: tuple[PredictionRow, ...] = ()  # one per decision, same order
    llm: dict | None = None  # fallback measurements when --llm-fallback is on (counts, changed ids, cost)


@dataclass(frozen=True)
class CleanStage:
    """Everything steps 1-6 produce; the agent reads only this, never the files written."""

    registry: Registry
    receipts: tuple[Receipt, ...]
    payments: dict[str, Payment]
    requests: tuple[Request, ...]
    log: QualityLog
    date_window: DateWindow  # plausible payment dates (D10 outside; the month filter checks the year inside)
    totals: dict[str, int]


def prepare(paths: Paths) -> CleanStage:
    """Steps 1-6: read, clean, group, write the clean base and the quality report."""
    registry = read_registry(paths.base / "centros_de_custo.xlsx")
    log = QualityLog()
    requests = [clean_requests.clean_request(raw, registry) for raw in read_all_requests(paths.base)]
    window = DateWindow.ending(max((q.sent_on for q in requests), default=dt.date.today()), years=DATE_WINDOW_YEARS)
    raw_receipts = read_all_receipts(paths.base, log)
    discarded_reading = sum(d.flag != Flag.TOTAL_LINE for d in log.discards)
    receipts = [r for raw in raw_receipts if (r := clean_receipt(raw, registry, log, window=window)) is not None]
    payments = group_payments(receipts, registry, log)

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
    write_quality_summary(log, totals, paths.quality_summary)
    return CleanStage(registry=registry, receipts=tuple(receipts), payments=payments, requests=tuple(requests),
                      log=log, totals=totals, date_window=window)


def decide_all(stage: CleanStage, llm_fallback: bool = False,
               fallback: Callable[[list[Request]], FallbackResult] = extract_supplier_spans) -> RunResult:
    """Steps 7-8: index, then per request extract -> [LLM fallback] -> candidates -> policy -> text -> second lock
    (if demoted: the row is rebuilt as escalar). With the fallback on, the decisions it changed are recorded
    against the parser-only decision of the same request."""
    index = PaymentIndex(stage.payments, stage.date_window)
    fields = {q.request_id: extract_fields(q, stage.registry) for q in stage.requests}
    llm_fields: dict[str, RequestFields] = {}
    llm: FallbackResult | None = None
    if llm_fallback:
        todo = [q for q in stage.requests
                if not fields[q.request_id].payroll and fields[q.request_id].supplier.kind == MatchKind.NONE]
        llm = fallback(todo)
        for rid, span in llm.spans.items():
            match = match_supplier(span, stage.registry) if span else None
            if match is not None and match.kind != MatchKind.NONE:
                llm_fields[rid] = replace(fields[rid], supplier=match, extracted_by="llm")

    decisions, rows, changed = [], [], []
    for request in stage.requests:
        rid = request.request_id
        used = llm_fields.get(rid, fields[rid])
        decision = decide(request, used, find_candidates(used, index), stage.registry)
        if rid in llm_fields:
            parser_only = decide(request, fields[rid], find_candidates(fields[rid], index), stage.registry)
            if (parser_only.action, parser_only.reason, to_row(parser_only, request).protocolo) != (
                    decision.action, decision.reason, to_row(decision, request).protocolo):
                changed.append(rid)
        row = to_row(decision, request)
        checked = recheck(decision, row, request, index, stage.registry)
        if checked is not decision:
            row = to_row(checked, request)
        decisions.append(checked)
        rows.append(row)

    summary = None
    if llm is not None:
        summary = {"pedidos_enviados": sum(1 for _ in llm.spans) + len(llm.failed_requests),
                   "chamadas": llm.calls, "lotes_com_falha": llm.failed_batches,
                   "trechos_devolvidos": sum(bool(s) for s in llm.spans.values()),
                   "trechos_rejeitados_fora_do_texto": len(llm.rejected),
                   "trechos_que_casaram_com_o_cadastro": len(llm_fields),
                   "decisoes_alteradas": sorted(changed), "custo_usd": llm.cost_usd, "segundos": llm.seconds}
    return RunResult(decisions=tuple(decisions), rows=tuple(rows), demoted=sum(d.demoted for d in decisions),
                     llm_calls=llm.calls if llm else 0, llm=summary)


def training_ids(paths: Paths) -> frozenset[str]:
    """Ids of the training answers (only the id column is read): they go to predicoes_treino.csv."""
    answers = paths.base / "treino" / "respostas_treino.csv"
    if not answers.exists():
        return frozenset()
    with open(answers, encoding="utf-8", newline="") as fh:
        return frozenset(r["id_pedido"] for r in csv.DictReader(fh))


def _summary(stage: CleanStage, result: RunResult, train: frozenset[str], queue: int, llm_fallback: bool) -> dict:
    delivered = [d for d in result.decisions if d.request_id not in train]
    return {
        "pedidos": len(result.decisions),
        "linhas_predicoes": len(delivered),
        "linhas_predicoes_treino": len(result.decisions) - len(delivered),
        "por_acao": dict(Counter(d.action.value for d in result.decisions)),
        "por_acao_predicoes": dict(Counter(d.action.value for d in delivered)),
        "por_motivo": dict(Counter(d.reason.value for d in result.decisions)),
        "rebaixados_segunda_trava": result.demoted,
        "motivos_rebaixamento": dict(Counter(r for d in result.decisions for r in d.lock_reasons)),
        "fila_revisao": queue,
        "fila_revisao_por_sinal": dict(Counter(s.value for d in result.decisions if d.action == Action.SEND
                                               for s in d.weak_signals)),
        "reserva_llm": {"ligada": llm_fallback, **(result.llm or {})},
        "base": stage.totals,
    }


def run(paths: Paths, llm_fallback: bool = False) -> RunResult:
    """Execute steps 1-9 and return the decisions. Pure orchestration: no rule lives here.
    Step 10 (the gate) is the `evaluate` command (build "harness de avaliação e gate de entrega")."""
    stage = prepare(paths)
    result = decide_all(stage, llm_fallback=llm_fallback)
    train = training_ids(paths)
    write_predictions([r for r in result.rows if r.id_pedido not in train], paths.predictions)
    write_predictions([r for r in result.rows if r.id_pedido in train], paths.training_predictions)
    by_id = {q.request_id: q for q in stage.requests}
    queue = write_review_queue(list(result.decisions), by_id, {r.id_pedido: r for r in result.rows},
                               paths.review_queue)
    write_run_summary(_summary(stage, result, train, queue, llm_fallback), paths.run_summary)
    return result
