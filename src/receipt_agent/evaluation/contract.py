"""Validate predicoes.csv / predicoes_treino.csv against the contract (ticket "Esquema e contrato do predicoes.csv").

Written from the contract, not imported from agent/output.py, so a bug in the writer shows up here.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

COLUMNS = ("id_pedido", "acao", "protocolo", "arquivo", "justificativa", "resposta_rascunho")
ACTIONS = frozenset({"enviar", "pedir_informacao", "escalar"})
PROTOCOL = re.compile(r"PAG-\d{4}-\d{6}")
LIST_SEPARATOR = " | "
LIST_MORE = "..."
LIST_MAX = 6
MAX_SENTENCES = 5  # politica_atendimento.md: "até 5 linhas"; the contract keeps one line, up to 5 sentences
# A sentence ends at . ! ? followed by an upper-case word or the end; "S.A. de" and "R$ 1.234,56" are not ends.
_SENTENCE_END = re.compile(r"[.!?]+(?=\s+[A-ZÀ-Ú]|\s*$)")


def read_rows(path: Path) -> list[dict[str, str]]:
    """Rows as dicts (the contract's columns). Raises UnicodeDecodeError on a file that is not UTF-8."""
    text = path.read_bytes().decode("utf-8")
    return list(csv.DictReader(io.StringIO(text.removeprefix("\ufeff"), newline="")))


def split_protocols(value: str) -> tuple[list[str], bool]:
    """'A | B | ...' -> (['A', 'B'], True). Empty -> ([], False)."""
    if not value:
        return [], False
    items = value.split(LIST_SEPARATOR)
    more = items[-1] == LIST_MORE
    return (items[:-1] if more else items), more


def count_sentences(text: str) -> int:
    text = text.strip()
    if not text:
        return 0
    ends = len(_SENTENCE_END.findall(text))
    return ends if text[-1] in ".!?" else ends + 1


def _canonical(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)  # QUOTE_MINIMAL: quotes only when needed
    return buf.getvalue()


def _shape(row: dict[str, str]) -> list[str]:
    """protocolo/arquivo per action (contract item 3)."""
    acao, protocolo, arquivo = row["acao"], row["protocolo"], row["arquivo"]
    items, more = split_protocols(protocolo)
    single = len(items) == 1 and not more and PROTOCOL.fullmatch(items[0])
    if acao == "enviar":
        if not single:
            return ["enviar sem exatamente um protocolo válido"]
        return [] if arquivo else ["enviar sem arquivo"]
    if acao == "escalar":
        if not protocolo and not arquivo:
            return []
        if single and arquivo:
            return []
        return ["escalar precisa de protocolo e arquivo juntos, ou os dois vazios"]
    # pedir_informacao
    problems = []
    if arquivo:
        problems.append("pedir_informacao com arquivo")
    if protocolo:
        if len(items) < 2 or not all(PROTOCOL.fullmatch(p) for p in items):
            problems.append("lista de pedir_informacao precisa de 2 ou mais protocolos válidos")
        if len(items) > LIST_MAX:
            problems.append(f"lista com mais de {LIST_MAX} protocolos")
        if more and len(items) != LIST_MAX:
            problems.append(f"' | ...' só depois de {LIST_MAX} protocolos")
        if len(set(items)) != len(items):
            problems.append("protocolo repetido na lista")
    return problems


def validate_file(path: Path, expected_ids: set[str]) -> list[str]:
    """Violations: column order, acao enum, protocolo/arquivo shape per action, ids (exactly `expected_ids`,
    sorted, no repeats), UTF-8 without BOM, CRLF, quotes only when needed, one-line text with up to 5 sentences.
    Each problem is one string, prefixed by the id when it belongs to a row."""
    if not path.exists():
        return [f"{path} não existe"]
    raw = path.read_bytes()
    problems = []
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("arquivo começa com BOM")
    try:
        text = raw.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as exc:
        return problems + [f"não é UTF-8 ({exc.reason} no byte {exc.start})"]

    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        return problems + ["arquivo vazio"]
    if tuple(rows[0]) != COLUMNS:
        return problems + [f"cabeçalho {rows[0]} difere de {list(COLUMNS)}"]
    if _canonical(rows) != text:
        canon = _canonical(rows).split("\r\n")
        mine = text.split("\r\n")
        line = next((i + 1 for i, (a, b) in enumerate(zip(canon, mine)) if a != b), min(len(canon), len(mine)))
        problems.append(f"formato fora do padrão (CRLF, aspas só quando necessário): primeira diferença na linha {line}")

    ids = []
    for n, values in enumerate(rows[1:], start=2):
        if len(values) != len(COLUMNS):
            problems.append(f"linha {n}: {len(values)} colunas")
            continue
        row = dict(zip(COLUMNS, values))
        rid = row["id_pedido"]
        ids.append(rid)
        if row["acao"] not in ACTIONS:
            problems.append(f"{rid}: acao {row['acao']!r} fora de {sorted(ACTIONS)}")
            continue
        problems += [f"{rid}: {p}" for p in _shape(row)]
        for col in ("justificativa", "resposta_rascunho"):
            if not row[col].strip():
                problems.append(f"{rid}: {col} vazia")
            if "\n" in row[col] or "\r" in row[col]:
                problems.append(f"{rid}: {col} com quebra de linha")
        if (n_sent := count_sentences(row["resposta_rascunho"])) > MAX_SENTENCES:
            problems.append(f"{rid}: resposta_rascunho com {n_sent} frases (máximo {MAX_SENTENCES})")

    seen = set()
    repeated = sorted({i for i in ids if i in seen or seen.add(i)})
    if repeated:
        problems.append(f"ids repetidos: {', '.join(repeated[:10])}")
    if ids != sorted(ids):
        problems.append("linhas fora da ordem de id_pedido")
    missing, extra = expected_ids - set(ids), set(ids) - expected_ids
    if missing:
        problems.append(f"faltam {len(missing)} ids: {', '.join(sorted(missing)[:10])}")
    if extra:
        problems.append(f"{len(extra)} ids a mais: {', '.join(sorted(extra)[:10])}")
    return problems
