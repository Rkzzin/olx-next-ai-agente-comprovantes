"""Text of the justificativa and the resposta_rascunho, by template, no LLM (Arquitetura).

justificativa reuses the training-set phrase of each Reason, adding detail only where the training
set does (area and CC on ESCALATE_AREA). Reasons the training set never shows (second lock, one-word
name, area without a cost center) get a phrase in the same style.

resposta_rascunho: one line, up to 5 short sentences (politica_atendimento.md, "Formato da resposta").
SEND cites supplier, date and amount; the account appears only as its last 4 digits; no barcode.
ASK says exactly what is missing and never lists the other payments. ESCALATE says the finance team
will reply and gives no data of the payment (the requester may lack permission to see it).
Nothing from the request text reaches the reply: it is untrusted input (AGENTS.md).
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from receipt_agent.config import PAYROLL_COST_CENTER
from receipt_agent.models import Action, Decision, Payment, Reason, Request

_NOT_FOUND = "Nenhum comprovante correspondente nos arquivos; escalar para o financeiro."
JUSTIFICATION: dict[Reason, str] = {  # Reason -> training-set phrase ({...} filled per decision)
    Reason.SEND_UNIQUE: "Pagamento único identificado; solicitante é da área dona do centro de custo.",
    Reason.SEND_SECOND_VIA: "Há duas vias do mesmo pagamento; vale a mais recente (2ª via).",
    Reason.SEND_WEAK_MATCH: "Pagamento identificado apesar de erro de grafia ou valor aproximado; área dona.",
    Reason.SEND_PAYROLL: "Folha: solicitante é de RH ou Finanças, áreas autorizadas.",
    Reason.ESCALATE_PAYROLL: "Folha: solicitante não é de RH ou Finanças.",
    Reason.ESCALATE_AREA: "Solicitante da área {area}; o centro de custo {cc} pertence a {owner}.",
    Reason.ESCALATE_NOT_FOUND: _NOT_FOUND,
    Reason.ESCALATE_UNKNOWN_SUPPLIER: _NOT_FOUND,  # the training set uses the same phrase for both
    Reason.ESCALATE_SECOND_LOCK: "Segunda trava recusou o envio ({lock}); escalar para o financeiro.",
    Reason.ASK_ONLY_SUPPLIER: "Pedido só cita o fornecedor, que tem vários pagamentos; perguntar data ou valor.",
    Reason.ASK_MULTIPLE: "Dois pagamentos diferentes do mesmo fornecedor no mês; perguntar data ou valor.",
    Reason.ASK_FULL_NAME: "Nome do fornecedor com uma palavra só; perguntar o nome completo antes de enviar.",
}

_MISSING = {
    ("data", "valor"): "a data exata ou o valor do pagamento",  # rule 3: "pergunte a data ou o valor"
    ("data",): "a data exata do pagamento",
    ("valor",): "o valor do pagamento",
}
_METHOD = {"PIX": "via PIX", "TED": "via TED"}


def justification(decision: Decision) -> str:
    if decision.reason == Reason.ESCALATE_AREA:
        if decision.requester_area is None:
            return "Solicitante fora do cadastro; escalar para o financeiro."
        if decision.cost_center is None:
            return (f"Solicitante da área {decision.requester_area}; "
                    "o pagamento não tem centro de custo identificável.")
        return JUSTIFICATION[Reason.ESCALATE_AREA].format(area=decision.requester_area, cc=decision.cost_center,
                                                          owner=decision.cost_center_owner or "outra área")
    if decision.reason == Reason.ASK_MULTIPLE and len(decision.candidates) > 2:
        # The training phrase says "Dois" even with 4 to 6 protocols; with more than two the text says
        # "Múltiplos" (sample check, issue 19). justificativa is not scored, so this changes no hit.
        return "Múltiplos" + JUSTIFICATION[Reason.ASK_MULTIPLE].removeprefix("Dois")
    if decision.reason == Reason.ESCALATE_SECOND_LOCK:
        return JUSTIFICATION[Reason.ESCALATE_SECOND_LOCK].format(lock=", ".join(decision.lock_reasons) or "sem motivo")
    return JUSTIFICATION[decision.reason]


def format_amount(amount: Decimal) -> str:
    """Decimal('1234.5') -> 'R$ 1.234,50'. The thousands separator matters: the second lock reads
    5 or more digits in a row as an account or barcode."""
    cents = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, frac = f"{cents:.2f}".split(".")
    return f"R$ {int(whole):,}".replace(",", ".") + f",{frac}"


def mask_account(account: str | None) -> str:
    """'341/1234/56789-0' -> 'final 7890' (rule 4: at most the last 4 digits)."""
    digits = re.sub(r"\D", "", account or "")
    return f"final {digits[-4:]}" if len(digits) >= 4 else ""


def _greeting(request: Request) -> str:
    first = request.requester.name.split()[0] if request.requester and request.requester.name.strip() else ""
    return f"Olá, {first}." if first else "Olá."


def _how_paid(payment: Payment) -> str:
    chosen = payment.chosen
    if chosen.payment_method == "BOL":
        return ", pago por boleto"
    how = _METHOD.get(chosen.payment_method or "", "")
    masked = mask_account(chosen.account)
    if how and masked:
        return f", {how} para a conta {masked}"
    return f", {how}" if how else ""


def _send(payment: Payment) -> str:
    when = payment.date.strftime("%d/%m/%Y") if payment.date else "data não registrada"
    amount = format_amount(payment.amount) if payment.amount is not None else "valor não registrado"
    if payment.effective_cost_center == PAYROLL_COST_CENTER:
        what = "da folha de pagamento"
    else:
        what = f"do pagamento ao fornecedor {payment.supplier.name if payment.supplier else payment.chosen.payee_name}"
    return (f"Segue em anexo o comprovante {what}, de {when}, no valor de {amount}{_how_paid(payment)}. "
            f"Protocolo {payment.protocol}. Qualquer dúvida, estamos à disposição.")


def _ask(decision: Decision) -> str:
    if decision.reason == Reason.ASK_FULL_NAME or decision.missing == ("nome completo",):
        return ("O nome do fornecedor informado não basta para identificar a empresa com segurança. "
                "Pode informar o nome completo (razão social) do fornecedor?")
    what = _MISSING.get(decision.missing, _MISSING[("data", "valor")])
    found = ("Encontramos mais de um pagamento para o fornecedor citado."
             if decision.reason == Reason.ASK_ONLY_SUPPLIER
             else "Encontramos mais de um pagamento que corresponde ao seu pedido.")
    return f"{found} Para enviar o comprovante certo, pode informar {what}?"


def _escalate(decision: Decision) -> str:
    if decision.reason == Reason.ESCALATE_NOT_FOUND:
        first = "Não localizamos um comprovante que corresponda aos dados informados."
    elif decision.reason == Reason.ESCALATE_UNKNOWN_SUPPLIER:
        first = "Não identificamos o fornecedor citado no nosso cadastro."
    else:  # permission (area, payroll) or second lock: say nothing about the payment
        first = "Seu pedido precisa de uma verificação do financeiro antes do envio do comprovante."
    return f"{first} Encaminhamos ao time financeiro, que vai retornar em breve."


def draft_reply(decision: Decision, request: Request) -> str:
    if decision.action == Action.SEND and decision.payment is not None:
        body = _send(decision.payment)
    elif decision.action == Action.ASK:
        body = _ask(decision)
    else:
        body = _escalate(decision)
    return f"{_greeting(request)} {body}"
