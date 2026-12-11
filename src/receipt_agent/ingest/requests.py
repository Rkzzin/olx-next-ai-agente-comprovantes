"""Requests from the three channels: pedidos.csv, slack_export.json, emails/*.eml.
Decoding only: the text goes on as written (cleaning.requests strips greeting and signature)."""
from __future__ import annotations

import csv
import email
import email.policy
import email.utils
import json
from pathlib import Path

from receipt_agent.models import RawRequest


def read_csv_requests(path: Path) -> list[RawRequest]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return [
            RawRequest(channel="csv", request_id=r["id_pedido"].strip(), sender_email=r["email"].strip(),
                       slack_id=None, declared_area=(r.get("area") or "").strip() or None, text=r["texto"],
                       sent_at=r["data_hora"].strip())
            for r in csv.DictReader(fh)
        ]


def read_slack_requests(path: Path) -> list[RawRequest]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        RawRequest(channel="slack", request_id=str(m["pedido_id"]).strip(), sender_email=None,
                   slack_id=str(m["user"]).strip(), declared_area=None, text=m.get("text") or "",
                   sent_at=str(m["ts"]))
        for m in data["messages"]
    ]


def read_email_requests(folder: Path) -> list[RawRequest]:
    """request_id = file name without .eml; declared_area = signature line (flag only)."""
    out = []
    for path in sorted(folder.glob("*.eml")):
        with open(path, "rb") as fh:
            msg = email.message_from_binary_file(fh, policy=email.policy.default)
        body = msg.get_body(preferencelist=("plain",))
        text = body.get_content() if body is not None else ""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        out.append(RawRequest(
            channel="email", request_id=path.stem, sender_email=email.utils.parseaddr(msg["From"] or "")[1],
            slack_id=None, declared_area=lines[-1] if lines else None, text=text, sent_at=str(msg["Date"] or ""),
        ))
    return out


def read_all_requests(base: Path) -> list[RawRequest]:
    folder = base / "pedidos"
    return [*read_csv_requests(folder / "pedidos.csv"), *read_slack_requests(folder / "slack_export.json"),
            *read_email_requests(folder / "emails")]
