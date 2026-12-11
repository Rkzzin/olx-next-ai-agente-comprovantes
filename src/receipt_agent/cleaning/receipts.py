"""RawReceipt -> Receipt, adding the flags a reader of the clean base must know."""
from __future__ import annotations

import re

from receipt_agent.cleaning import normalize as n
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import DateWindow, Discard, Flag, RawReceipt, Receipt, Registry

_PARTIAL_PROTOCOL = re.compile(r"PAG-?\d{0,4}-?\d{0,5}")


def _empty(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def clean_receipt(raw: RawReceipt, registry: Registry, log: QualityLog, *, window: DateWindow) -> Receipt | None:
    """None (and a Discard in the log) only when there is no valid protocol.

    Every other defect keeps the record: the field becomes empty (date, amount, CC, CNPJ) or stays as
    written (payee), and a flag tells the reader of the clean base. Representation fixes (formats,
    mojibake, CC spelling, letterless CNPJ) are counted in the log only."""
    src = raw.source
    protocol = n.normalize_protocol(raw.protocol)
    if protocol is None:
        if _empty(raw.protocol):
            detail = "ausente"
        elif _PARTIAL_PROTOCOL.fullmatch(str(raw.protocol).strip().upper()):
            detail = "truncado"
        else:
            detail = "malformado"
        log.discard(Discard(source=src, flag=Flag.PROTOCOL_MALFORMED), detail)
        return None
    if str(raw.protocol).strip() != protocol:
        log.note(Flag.PROTOCOL_MALFORMED, src, "sem_hifen")

    flags = set(raw.flags)
    glued_pair = Flag.TXT_FIELDS_GLUED in raw.flags

    def flag(code: Flag, detail: str) -> None:
        flags.add(code)
        log.note(code, src, detail)

    # date (D10): invalid stays empty; day and month are never swapped (V4); outside the window: kept, flagged
    date = n.parse_date(raw.date)
    if date is None:
        if _empty(raw.date):
            flag(Flag.DATE_INVALID, "par_colado_ambiguo" if glued_pair else "ausente")
        elif isinstance(raw.date, str) and n.date_parts(raw.date):
            flag(Flag.DATE_INVALID, "impossivel")
            if n.date_if_day_month_swapped(raw.date):
                log.date_swap.append(src)
        else:
            flag(Flag.DATE_INVALID, "formato_desconhecido")
    elif date not in window:
        flag(Flag.DATE_INVALID, "fora_da_janela_mantida")

    # amount (D11): zero, negative or unreadable stays empty
    amount = n.parse_amount(raw.amount, raw.layout)
    if amount is None:
        if _empty(raw.amount):
            flag(Flag.AMOUNT_INVALID, "par_colado_ambiguo" if glued_pair else "ausente")
        elif n.parse_amount_signed(raw.amount, raw.layout) is not None:
            flag(Flag.AMOUNT_INVALID, "zero_ou_negativo")
        else:
            flag(Flag.AMOUNT_INVALID, "formato_desconhecido")

    # payee: encoding repaired (representation), spaces collapsed
    payee_raw = raw.payee_name or ""
    payee = " ".join(n.fix_mojibake(payee_raw).split())
    if n.fix_mojibake(payee_raw) != payee_raw:
        log.note(Flag.TXT_CP1252, src, "mojibake_corrigido")

    # CNPJ (D13)
    cnpj = n.normalize_cnpj(raw.cnpj) if isinstance(raw.cnpj, str) else None
    supplier = None
    if _empty(raw.cnpj):
        flag(Flag.CNPJ_INVALID, "ausente")
    elif cnpj is None:
        flag(Flag.CNPJ_INVALID, "tamanho_invalido")
    else:
        if "O" in str(raw.cnpj).upper():
            flag(Flag.CNPJ_INVALID, "letra_O_lida_como_zero")
        supplier = registry.supplier_by_cnpj(cnpj)
        if supplier is None:
            flag(Flag.CNPJ_INVALID, "fora_do_cadastro")

    # payee vs registry (D14), only when the CNPJ identifies the supplier
    if not payee:
        flag(Flag.PAYEE_DIFFERS, "ausente")
    elif supplier is not None and n.normalize_name(payee) != n.normalize_name(supplier.name):
        flag(Flag.PAYEE_DIFFERS, "difere_do_cadastro")

    # cost center (D12): outside the table or missing -> empty; payments uses the supplier default
    cc_raw = raw.cost_center if isinstance(raw.cost_center, str) else None
    cost_center = n.normalize_cost_center(cc_raw, registry.cost_centers.keys())
    if cost_center is None:
        flag(Flag.COST_CENTER_INVALID, "ausente" if _empty(raw.cost_center) else "fora_da_tabela")
    elif cc_raw.strip() != cost_center:
        log.note(Flag.COST_CENTER_INVALID, src, "grafia_corrigida")

    # payment method (D15) and via (D16)
    method = n.normalize_payment_method(raw.payment_method)
    if method is None:
        flag(Flag.PAYMENT_METHOD_VARIANT, "ausente" if _empty(raw.payment_method) else "nao_reconhecida")
    elif str(raw.payment_method).strip() != method:
        log.note(Flag.PAYMENT_METHOD_VARIANT, src, "grafia")
    via = n.normalize_via(raw.via)
    if _empty(raw.via):
        flag(Flag.VIA_VARIANT, "ausente_assumida_1")
    elif str(raw.via).strip() not in ("1", "2"):
        log.note(Flag.VIA_VARIANT, src, "grafia")

    return Receipt(
        protocol=protocol, date=date, amount=amount, payee_name=payee, cnpj=cnpj, cost_center=cost_center,
        payment_method=method, account=(raw.account or "").strip() or None,
        barcode=(raw.barcode or "").strip() or None, via=via, layout=raw.layout, source=src,
        flags=frozenset(flags),
    )
