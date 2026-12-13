"""Generate docs/relatorio_qualidade.md from the QualityLog: one table row per defect
(code, description, count, treatment, example file:line) and recovered/discarded per file.

The report is versioned, so it must be deterministic and carry no base values: examples cite only
file, sheet and line (AGENTS.md)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from receipt_agent.config import DATE_WINDOW_YEARS
from receipt_agent.ingest.quality_log import QualityLog
from receipt_agent.models import Flag, SourceRef

READING_DISCARDS = frozenset({Flag.XML_RECOVERED, Flag.TXT_FIELDS_GLUED, Flag.TXT_EXTRA_EMPTY_FIELD,
                              Flag.FIXED_WIDTH_TRUNCATED})

DESCRIPTIONS: dict[Flag, tuple[str, str]] = {  # flag -> (defeito, tratamento)
    Flag.XML_RECOVERED: ("XML malformado: `&` sem escape, tag não fechada, arquivo truncado",
                         "leitura registro a registro; `&` escapado só conta; registro com tag quebrada "
                         "é lido em modo tolerante e marcado D1"),
    Flag.TXT_CP1252: ("Encoding: TXT em cp1252",
                      "decodifica UTF-8 e, se falhar, cp1252; o conserto de mojibake (UTF-8 lido como latin-1) "
                      "existe no código, mas esta base não tem nenhum caso; só contagem"),
    Flag.XML_WRONG_ENCODING_DECL: ("XML declara ISO-8859-1, mas os bytes são UTF-8",
                                   "lê como UTF-8 ignorando a declaração; só contagem"),
    Flag.TXT_FIELDS_GLUED: ("TXT `;` com delimitador faltando (campos colados)",
                            "separa quando só uma posição serve; se duas servem só no mesmo par de campos, "
                            "mantém o registro com o par vazio e marca D4; senão descarta"),
    Flag.TXT_EXTRA_EMPTY_FIELD: ("TXT `\\|` com campo vazio extra", "remove o campo vazio quando só uma remoção serve"),
    Flag.FIXED_WIDTH_TRUNCATED: ("Largura fixa com menos de 103 caracteres", "sem protocolo completo: descarta"),
    Flag.TOTAL_LINE: ("Linha TOTAL no TXT ou no Excel", "descarta"),
    Flag.XLSX_HEADER_VARIANT: ("Excel: cabeçalho nas linhas 1 a 5, nomes e ordem variados, abas `aux`, linhas em branco",
                               "acha o cabeçalho por sinônimos; abas sem cabeçalho (e sem protocolo) e linhas em branco "
                               "só contam; aba com protocolos e cabeçalho não reconhecido para o run"),
    Flag.PROTOCOL_MALFORMED: ("Protocolo sem hífen, ausente ou truncado",
                              "sem hífen: corrige a representação; ausente ou truncado: descarta"),
    Flag.DATE_INVALID: ("Data ausente, impossível (mês 13, 31/04, `xxx`) ou fora da janela (depois do pedido "
                        f"mais recente da base ou mais de {DATE_WINDOW_YEARS} anos antes dele)",
                        "ausente ou impossível: campo vazio e D10, nunca troca dia e mês; "
                        "fora da janela: mantém a data e marca D10"),
    Flag.AMOUNT_INVALID: ("Valor ausente, zero, negativo ou ilegível", "campo vazio e D11"),
    Flag.COST_CENTER_INVALID: ("Centro de custo ausente ou fora da tabela; grafia variante (`CCFIN06`, `FIN-06`)",
                               "grafia: corrige; ausente ou fora da tabela: campo vazio e D12, e o pagamento usa "
                               "o CC padrão do fornecedor (regra 2)"),
    Flag.CNPJ_INVALID: ("CNPJ ausente, com tamanho errado, com letra O ou fora do cadastro",
                        "letra O lida como zero (marca D13); tamanho errado: campo vazio e D13; "
                        "fora do cadastro: mantém e marca D13"),
    Flag.PAYEE_DIFFERS: ("Nome do favorecido difere do cadastro do CNPJ", "mantém o nome escrito e marca D14"),
    Flag.PAYMENT_METHOD_VARIANT: ("Forma de pagamento em grafias variadas", "normaliza para PIX, TED ou BOL"),
    Flag.VIA_VARIANT: ("Via em grafias variadas (`1ª via`, `2`)", "normaliza para 1 ou 2"),
    Flag.DUPLICATE_PROTOCOL: ("Mesmo protocolo em mais de um registro (cópia ou 2ª via)",
                              "um pagamento só; vale a via mais recente (regra 3); D17 no pagamento"),
}

DETAIL_LABELS = {
    "arquivo_malformado": "arquivos malformados", "e_comercial_sem_escape": "`&` sem escape",
    "tag_nao_fechada": "tag não fechada (recuperado)", "registro_truncado": "registro truncado (recuperado)",
    "registro_truncado_sem_protocolo": "truncado sem protocolo (descartado)",
    "mojibake_corrigido": "mojibake desfeito", "registro_em_txt_cp1252": "registros em TXT cp1252",
    "separado": "separados", "ambiguo_par_esvaziado": "ambíguos, par vazio",
    "ambiguo_descartado": "ambíguos, descartados", "removido": "removidos", "descartado": "descartados",
    "largura_menor_mantida": "curta com protocolo (mantida)", "largura_maior_mantida": "longa (mantida)",
    "aba_sem_cabecalho": "abas sem cabeçalho", "linha_em_branco": "linhas em branco",
    "linha_nao_reconhecida": "linhas não reconhecidas (descartadas)",
    "ausente": "ausente", "truncado": "truncado (descartado)", "malformado": "malformado (descartado)",
    "sem_hifen": "sem hífen", "impossivel": "impossível", "formato_desconhecido": "ilegível (ex.: mês `xxx`)",
    "fora_da_janela_mantida": "fora da janela (mantida)", "par_colado_ambiguo": "vazio por campo colado ambíguo",
    "zero_ou_negativo": "zero ou negativo", "fora_da_tabela": "fora da tabela", "grafia_corrigida": "grafia corrigida",
    "pagamento_usa_cc_padrao_do_fornecedor": "pagamentos com CC padrão do fornecedor",
    "tamanho_invalido": "tamanho inválido", "letra_O_lida_como_zero": "letra O", "fora_do_cadastro": "fora do cadastro",
    "difere_do_cadastro": "difere do cadastro", "nao_reconhecida": "não reconhecida", "grafia": "grafia variante",
    "ausente_assumida_1": "ausente (assumida 1)", "copia_mesma_via": "cópias da mesma via",
    "segunda_via": "grupos com 2ª via",
}

TOTAL_LABELS = (
    ("arquivos_comprovantes", "Arquivos de comprovantes lidos"),
    ("registros_encontrados", "Registros encontrados (lidos + descartados na leitura; sem linhas TOTAL)"),
    ("registros_lidos", "Registros lidos"),
    ("registros_xml_registro_a_registro", "Registros lidos de XML malformado, registro a registro (D1)"),
    ("registros_recuperados_d1", "Desses, com a própria tag quebrada (lidos em modo tolerante, marcados D1)"),
    ("linhas_total", "Linhas TOTAL descartadas (não são registros)"),
    ("descartados", "Registros descartados (truncados ou sem protocolo válido)"),
    ("registros_base_limpa", "Registros na base limpa"),
    ("pagamentos", "Pagamentos (protocolos únicos)"),
    ("pagamentos_com_copias", "Pagamentos com mais de um registro (cópia ou 2ª via)"),
    ("pagamentos_sem_fornecedor", "Pagamentos sem fornecedor identificado (CNPJ e nome não batem com o cadastro)"),
    ("pagamentos_sem_centro_custo", "Pagamentos sem centro de custo efetivo (sem CC e sem fornecedor)"),
    ("pedidos", "Pedidos"),
    ("pedidos_solicitante_fora_cadastro", "Pedidos de solicitante fora do cadastro"),
    ("pedidos_area_declarada_diverge", "Pedidos com área declarada diferente do cadastro"),
)


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def ref(s: SourceRef) -> str:
    where = f"{s.file} [{s.sheet}]" if s.sheet else s.file
    return f"`{where}:{s.line}`" if s.line is not None else f"`{where}`"


def detail_label(detail: str) -> str:
    if detail.startswith("cabecalho_linha_"):
        return f"abas com cabeçalho na linha {detail.rsplit('_', 1)[1]}"
    return DETAIL_LABELS.get(detail, detail)


def render_quality_report(log: QualityLog, totals: dict[str, int]) -> str:
    out = [
        "# Relatório de qualidade dos dados",
        "",
        "Gerado por `uv run python -m receipt_agent run` a partir de `data/base_candidato/` (fora do git). "
        "Não editar à mão. Exemplos citam só arquivo, aba e linha, nunca valores da base.",
        "",
        "Princípio (ticket \"Política de defeitos de dados\"): normalizar só a representação, nunca o conteúdo. "
        "Um registro só é descartado quando é linha TOTAL ou não tem protocolo válido. Flag no registro "
        "(coluna `flags` da base limpa) só quando quem lê precisa saber; correção de representação só conta aqui.",
        "",
        "## Resumo",
        "",
        "| Item | Quantidade |",
        "| --- | ---: |",
    ]
    out += [f"| {label} | {fmt(totals[key])} |" for key, label in TOTAL_LABELS if key in totals]
    out += [
        "",
        "## Defeitos",
        "",
        "| Código | Defeito | Ocorrências | Detalhe | Tratamento | Exemplos |",
        "| --- | --- | ---: | --- | --- | --- |",
    ]
    for flag in Flag:
        description, treatment = DESCRIPTIONS[flag]
        details = sorted(((d, n) for (f, d), n in log.details.items() if f == flag), key=lambda x: (-x[1], x[0]))
        detail_txt = "; ".join(f"{detail_label(d)} {fmt(n)}" for d, n in details) or "-"
        examples = ", ".join(ref(s) for s in log.examples.get(flag, [])) or "-"
        out.append(f"| {flag.value} | {description} | {fmt(log.counts[flag])} | {detail_txt} | {treatment} | {examples} |")

    impossible = log.details[(Flag.DATE_INVALID, "impossivel")]
    swap = sorted(log.date_swap, key=lambda s: (s.file, s.sheet or "", s.line or 0))
    out += [
        "",
        "## Data impossível: por que não trocamos dia e mês",
        "",
        f"{fmt(impossible)} registros têm data impossível (mês 13 ou 00, 31/04, 30/02). Só {fmt(len(swap))} "
        "ficariam válidos trocando dia e mês. Não trocamos: a troca é um palpite sobre o conteúdo (só dá certo "
        "por acaso quando o dia é até 12), uma data errada pode casar o pedido com outro pagamento (envio "
        "indevido) e iria para a resposta ao solicitante, enquanto a data vazia só deixa de casar (erro seguro). "
        "Decidido no ticket \"Desenho do código\" (V4). Gatilho para rever: uma origem inteira com padrão mm/dd "
        "consistente vira regra de representação daquela origem.",
        "",
        "Pendência para o financeiro corrigir na origem (arquivo e linha, sem valores):",
        "",
    ]
    out += [f"- {ref(s)}" for s in swap] or ["- nenhuma"]

    reading = Counter(d.source.file for d in log.discards if d.flag in READING_DISCARDS)
    files = sorted({f for f, _ in log.files})
    rows = [(f, log.files[(f, "lidos")], log.files[(f, "recuperados")], reading[f]) for f in files]
    rows = [r for r in rows if r[2] or r[3]]
    out += [
        "",
        "## XML malformado e linhas perdidas na leitura, por arquivo",
        "",
        "Só arquivos lidos registro a registro (XML malformado) ou com registro truncado ou ambíguo descartado "
        "na leitura. Linhas TOTAL e registros sem protocolo (D9) estão nas linhas D7 e D9 acima.",
        "",
        "| Arquivo | Lidos | Lidos registro a registro | Descartados na leitura |",
        "| --- | ---: | ---: | ---: |",
    ]
    out += [f"| `{f}` | {fmt(a)} | {fmt(b)} | {fmt(c)} |" for f, a, b, c in rows]
    return "\n".join(out) + "\n"


def write_quality_report(log: QualityLog, totals: dict[str, int], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_quality_report(log, totals), encoding="utf-8")


def quality_summary(log: QualityLog, totals: dict[str, int]) -> dict:
    """Counts the harness compares with the reference base (data drift, ticket "Robustez para base nova").
    Counts only, no base values. `defeitos` are numerators; `registros.lidos` (receipts) and
    `registros.pagamentos` (payments) are the denominators."""
    d = log.details
    return {
        "registros": {
            "encontrados": totals["registros_encontrados"],
            "lidos": totals["registros_lidos"],
            "descartados": totals["descartados"],
            "base_limpa": totals["registros_base_limpa"],
            "pagamentos": totals["pagamentos"],
        },
        "linhas_nao_reconhecidas": d[(Flag.PROTOCOL_MALFORMED, "linha_nao_reconhecida")],
        "defeitos": {
            "sem_protocolo": d[(Flag.PROTOCOL_MALFORMED, "ausente")],
            "data_ilegivel": d[(Flag.DATE_INVALID, "formato_desconhecido")],
            "data_impossivel": d[(Flag.DATE_INVALID, "impossivel")],
            "valor_invalido": log.counts[Flag.AMOUNT_INVALID],
            "centro_custo_ausente_ou_fora": d[(Flag.COST_CENTER_INVALID, "ausente")]
            + d[(Flag.COST_CENTER_INVALID, "fora_da_tabela")],
            "pagamentos_sem_fornecedor": totals["pagamentos_sem_fornecedor"],
        },
    }


def write_quality_summary(log: QualityLog, totals: dict[str, int], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(quality_summary(log, totals), indent=2, sort_keys=True) + "\n", encoding="utf-8")
