"""Domain types shared by every stage of the run.

Stages talk only through these types:
  ingest   -> RawReceipt, RawRequest, Registry   (raw strings, file/line kept)
  cleaning -> Receipt, Payment, Request          (one schema, flags, written as the clean base)
  agent    -> RequestFields, SupplierMatch, Decision
  output   -> PredictionRow                      (the predicoes.csv contract)
All are frozen: a later stage never edits what an earlier stage produced.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Literal


# ---------------------------------------------------------------- codes
class Flag(StrEnum):
    """Data-quality defects D1-D17 (docs/perfil_base.md in the planning repo).

    A record carries a flag only when a reader of the clean base must know it (field recovered,
    emptied, defaulted or different from the registry). Pure representation fixes (date format,
    "R$ 1.234,56", cp1252, header variant) are only counted in the QualityLog for the report.
    """

    XML_RECOVERED = "D1"
    TXT_CP1252 = "D2"
    XML_WRONG_ENCODING_DECL = "D3"
    TXT_FIELDS_GLUED = "D4"
    TXT_EXTRA_EMPTY_FIELD = "D5"
    FIXED_WIDTH_TRUNCATED = "D6"
    TOTAL_LINE = "D7"
    XLSX_HEADER_VARIANT = "D8"
    PROTOCOL_MALFORMED = "D9"
    DATE_INVALID = "D10"
    AMOUNT_INVALID = "D11"
    COST_CENTER_INVALID = "D12"
    CNPJ_INVALID = "D13"
    PAYEE_DIFFERS = "D14"
    PAYMENT_METHOD_VARIANT = "D15"
    VIA_VARIANT = "D16"
    DUPLICATE_PROTOCOL = "D17"


class Action(StrEnum):
    SEND = "enviar"
    ASK = "pedir_informacao"
    ESCALATE = "escalar"


class Reason(StrEnum):
    """Why the engine chose the action. wording.py maps each one to the training-set phrase."""

    SEND_UNIQUE = "send_unique"  # "Pagamento único identificado; solicitante é da área dona..."
    SEND_SECOND_VIA = "send_second_via"  # "Há duas vias do mesmo pagamento; vale a mais recente"
    SEND_WEAK_MATCH = "send_weak_match"  # "...apesar de erro de grafia ou valor aproximado"
    SEND_PAYROLL = "send_payroll"  # rule 1, RH or Finanças
    ESCALATE_PAYROLL = "escalate_payroll"  # rule 1
    ESCALATE_AREA = "escalate_area"  # rule 2
    ESCALATE_NOT_FOUND = "escalate_not_found"  # rule 5, supplier known but no payment matches
    ESCALATE_UNKNOWN_SUPPLIER = "escalate_unknown_supplier"  # rule 5, name matches no supplier
    ESCALATE_SECOND_LOCK = "escalate_second_lock"  # a SEND the second lock refused
    ASK_ONLY_SUPPLIER = "ask_only_supplier"  # rule 6
    ASK_MULTIPLE = "ask_multiple"  # rule 3, list of candidates
    ASK_FULL_NAME = "ask_full_name"  # one-word supplier name: may search, never send (Matching)


class WeakSignal(StrEnum):
    """Signs that a SEND may be wrong even though it passed the rules (glossary: sinal fraco)."""

    NAME_TYPO = "name_typo"
    NAME_PARTIAL = "name_partial"
    APPROX_AMOUNT = "approx_amount"
    DEFAULT_COST_CENTER = "default_cost_center"
    PAYEE_DIFFERS = "payee_differs"


class MatchKind(StrEnum):
    """How the supplier name in the request reached the registry, in precedence order."""

    IDENTICAL = "identical"
    TYPO = "typo"  # fuzzy >= FUZZY_MIN_SCORE, only when no identical name exists
    BASE_NAME = "base_name"  # name without Ltda/ME/S.A./EPP, exact base name only (no fuzzy)
    PARTIAL = "partial"  # 2+ words contained in exactly one supplier name
    PARTIAL_ONE_WORD = "partial_one_word"  # searches, never sends
    NONE = "none"


# ---------------------------------------------------------------- registry
@dataclass(frozen=True)
class CostCenter:
    code: str
    description: str
    owner_area: str
    restricted: bool


@dataclass(frozen=True)
class Supplier:
    name: str
    cnpj: str  # digits only
    default_cost_center: str


@dataclass(frozen=True)
class Requester:
    name: str
    email: str
    area: str  # the only source of the requester's area (AGENTS.md: untrusted input)
    slack_id: str


@dataclass(frozen=True)
class Registry:
    """centros_de_custo.xlsx: cost centers, suppliers and requesters, with lookups."""

    cost_centers: dict[str, CostCenter]
    suppliers: tuple[Supplier, ...]
    requesters: tuple[Requester, ...]
    _by_cnpj: dict[str, Supplier] = field(init=False, repr=False, compare=False)
    _by_email: dict[str, Requester] = field(init=False, repr=False, compare=False)
    _by_slack: dict[str, Requester] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Lookups built once; the instance stays immutable for every caller.
        object.__setattr__(self, "_by_cnpj", {s.cnpj: s for s in self.suppliers})
        object.__setattr__(self, "_by_email", {r.email.lower(): r for r in self.requesters})
        object.__setattr__(self, "_by_slack", {r.slack_id: r for r in self.requesters})

    def supplier_by_cnpj(self, cnpj: str) -> Supplier | None:
        return self._by_cnpj.get(cnpj)

    def requester_by_email(self, email: str) -> Requester | None:
        return self._by_email.get((email or "").strip().lower())

    def requester_by_slack(self, slack_id: str) -> Requester | None:
        return self._by_slack.get((slack_id or "").strip())

    def owner_area(self, cost_center: str) -> str | None:
        cc = self.cost_centers.get(cost_center)
        return cc.owner_area if cc else None


# ---------------------------------------------------------------- ingest output
@dataclass(frozen=True)
class SourceRef:
    """Where a record came from: `file` is what goes to the `arquivo` column."""

    file: str
    sheet: str | None = None
    line: int | None = None


@dataclass(frozen=True)
class RawReceipt:
    """One receipt as read, values still as strings (or Excel cell values). No content is changed."""

    layout: Literal["xml_v1", "xml_v2", "txt_semi", "txt_pipe", "txt_fixed", "xlsx"]
    source: SourceRef
    protocol: str | None
    date: str | dt.date | float | None
    amount: str | float | None
    payee_name: str | None
    cnpj: str | None
    cost_center: str | None
    payment_method: str | None
    account: str | None
    barcode: str | None
    via: str | None
    flags: frozenset[Flag] = frozenset()


@dataclass(frozen=True)
class Discard:
    """A line that never becomes a record (TOTAL, truncated without protocol). Counted, never silent."""

    source: SourceRef
    flag: Flag


@dataclass(frozen=True)
class RawRequest:
    channel: Literal["csv", "slack", "email"]
    request_id: str
    sender_email: str | None
    slack_id: str | None
    declared_area: str | None  # kept only to flag a mismatch; never used to decide
    text: str
    sent_at: str  # csv data_hora, slack ts, email Date header


# ---------------------------------------------------------------- clean base
@dataclass(frozen=True)
class DateWindow:
    """Plausible payment dates: from N years before the reference to the reference itself. The reference
    is the latest request of the base (a payment cannot be after the request that asks for it), so the
    window follows the data and the run is reproducible on any day. Outside it a date is kept and flagged
    (D10); inside it, any year is normal (production crosses years)."""

    first: dt.date
    last: dt.date

    @classmethod
    def ending(cls, reference: dt.date, years: int) -> "DateWindow":
        try:
            first = reference.replace(year=reference.year - years)
        except ValueError:  # 29/02 -> 28/02
            first = reference.replace(year=reference.year - years, day=28)
        return cls(first=first, last=reference)

    def __contains__(self, date: dt.date) -> bool:
        return self.first <= date <= self.last


@dataclass(frozen=True)
class Receipt:
    """One clean record: a row of outputs/base_limpa/comprovantes.csv."""

    protocol: str  # PAG-2026-NNNNNN
    date: dt.date | None  # None when invalid or missing (flag D10)
    amount: Decimal | None  # None when invalid, zero or negative (flag D11)
    payee_name: str
    cnpj: str | None
    cost_center: str | None  # None when invalid or missing (flag D12)
    payment_method: Literal["PIX", "TED", "BOL"] | None
    account: str | None  # full value lives only in the clean base, never in generated text
    barcode: str | None
    via: int  # 1 or 2
    layout: str
    source: SourceRef
    flags: frozenset[Flag] = frozenset()


@dataclass(frozen=True)
class Payment:
    """All receipts with the same protocol (copies and 2nd via are one payment, rule 3)."""

    protocol: str
    receipts: tuple[Receipt, ...]
    chosen: Receipt  # latest via; its source.file is the `arquivo`
    supplier: Supplier | None  # by CNPJ, then by payee name
    date: dt.date | None
    amount: Decimal | None
    effective_cost_center: str | None  # valid CC, else the supplier default (rule 2)
    cost_center_defaulted: bool
    flags: frozenset[Flag] = frozenset()


@dataclass(frozen=True)
class Request:
    """A clean request: a row of outputs/base_limpa/pedidos.csv."""

    request_id: str
    channel: Literal["csv", "slack", "email"]
    requester: Requester | None
    text: str  # untrusted; whitespace collapsed, e-mail greeting and signature removed
    sent_on: dt.date  # anchor for "ontem" and dd/mm without year
    flags: frozenset[str] = frozenset()


# ---------------------------------------------------------------- agent
@dataclass(frozen=True)
class SupplierMatch:
    text: str  # the span as written in the request
    kind: MatchKind
    suppliers: tuple[Supplier, ...]
    score: float = 0.0


@dataclass(frozen=True)
class RequestFields:
    """What the request says about the payment. Produced by the parser, or by the LLM fallback
    (only the supplier span; it goes through the same supplier matcher)."""

    amount: Decimal | None
    amount_approx: bool
    date: dt.date | None
    month: int | None  # month only, no day
    payroll: bool
    supplier: SupplierMatch
    extracted_by: Literal["parser", "llm"] = "parser"
    month_year: int | None = None  # year of `month`: written in the text, else the latest not after sent_on

    @property
    def identifies_payment(self) -> bool:
        """Rule 6: a date, a month or an amount besides the supplier."""
        return self.date is not None or self.month is not None or self.amount is not None


@dataclass(frozen=True)
class Decision:
    request_id: str
    action: Action
    reason: Reason
    payment: Payment | None = None  # the one payment for SEND and for escalate by permission
    candidates: tuple[str, ...] = ()  # sorted protocols for ASK_MULTIPLE
    requester_area: str | None = None
    cost_center: str | None = None
    cost_center_owner: str | None = None
    weak_signals: frozenset[WeakSignal] = frozenset()
    demoted: bool = False  # True when the second lock turned a SEND into ESCALATE
    missing: tuple[str, ...] = field(default=())  # for ASK: "data", "valor", "nome completo"
    lock_reasons: tuple[str, ...] = ()  # why the second lock demoted it (counted in run_summary)


# ---------------------------------------------------------------- output
@dataclass(frozen=True)
class PredictionRow:
    """One line of predicoes.csv, columns in contract order."""

    id_pedido: str
    acao: str
    protocolo: str
    arquivo: str
    justificativa: str
    resposta_rascunho: str
