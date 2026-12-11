"""RawRequest -> Request: requester and area from the registry only, anchor date, clean text."""
from __future__ import annotations

import datetime as dt
import email.utils
import re

from receipt_agent.models import RawRequest, Registry, Request

SLACK_TZ = dt.timezone(dt.timedelta(hours=-3))  # the company's local time; ts is a UTC epoch
_GREETING = re.compile(r"^(ol[aá]|oi|prezad[oa]s?|bom dia|boa tarde|boa noite)\b.*,$", re.I)
_SIGN_OFF = re.compile(r"^(obrigad[oa]|att|atenciosamente|abs|abraços|grat[oa])\b", re.I)

FLAG_UNKNOWN_REQUESTER = "solicitante_fora_do_cadastro"
FLAG_DECLARED_AREA_DIFFERS = "area_declarada_diverge"


def _email_body(text: str) -> str:
    """Drop the greeting line and everything from the sign-off on (name and area signature)."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and _GREETING.match(lines[0]):
        lines = lines[1:]
    for i, line in enumerate(lines):
        if _SIGN_OFF.match(line):
            lines = lines[:i]
            break
    return " ".join(lines)


def anchor_date(raw: RawRequest) -> dt.date:
    """The day the request was sent: anchor for "ontem" and dd/mm without a year."""
    s = raw.sent_at.strip()
    if raw.channel == "csv":
        return dt.datetime.strptime(s[:16], "%Y-%m-%d %H:%M").date()
    if raw.channel == "slack":
        return dt.datetime.fromtimestamp(float(s), SLACK_TZ).date()
    return email.utils.parsedate_to_datetime(s).date()  # in the sender's own offset


def clean_request(raw: RawRequest, registry: Registry) -> Request:
    """A declared area that differs from the registry becomes a flag; it never changes the area."""
    requester = (registry.requester_by_email(raw.sender_email) if raw.sender_email
                 else registry.requester_by_slack(raw.slack_id or ""))
    flags: set[str] = set()
    if requester is None:
        flags.add(FLAG_UNKNOWN_REQUESTER)
    elif raw.declared_area and raw.declared_area.strip() != requester.area:
        flags.add(FLAG_DECLARED_AREA_DIFFERS)
    text = _email_body(raw.text) if raw.channel == "email" else raw.text
    try:
        sent_on = anchor_date(raw)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{raw.request_id}: data do pedido ilegível ({raw.sent_at!r})") from exc
    return Request(request_id=raw.request_id, channel=raw.channel, requester=requester,
                   text=" ".join(text.split()), sent_on=sent_on, flags=frozenset(flags))
