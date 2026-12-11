"""Skipped without data/base_candidato/: profile counts and the training files.

Numbers are the ones measured on the published base (docs/relatorio_qualidade.md, 2026-12-11).
The training gate itself (actions) belongs to the harness build; here only what cleaning can promise:
every protocol + file in the training answers exists, and the `arquivo` is the chosen copy."""
import csv
from dataclasses import replace
from pathlib import Path

import pytest

from receipt_agent import pipeline
from receipt_agent.config import Paths
from receipt_agent.models import Flag

BASE = Path(__file__).resolve().parents[1] / "data" / "base_candidato"
pytestmark = pytest.mark.skipif(not (BASE / "centros_de_custo.xlsx").exists(), reason="base do case ausente")

PROFILE_UNIQUE_PROTOCOLS = 145_425  # docs/perfil_base.md (planning repo), valid protocols only


@pytest.fixture(scope="module")
def stage(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("real")
    paths = replace(Paths(), base=BASE, outputs=tmp, clean_base=tmp / "base_limpa",
                    quality_report=tmp / "relatorio_qualidade.md")
    return pipeline.prepare(paths)


def test_every_record_is_accounted_for(stage):
    t = stage.totals
    assert t["arquivos_comprovantes"] == 175
    assert t["registros_encontrados"] == 150_000  # README: 150.000 records
    lost_reading = t["registros_encontrados"] - t["registros_lidos"]
    assert lost_reading == 65  # 1 truncated XML record + 64 truncated fixed-width lines, none with a protocol
    no_protocol = t["registros_lidos"] - t["registros_base_limpa"]
    assert t["descartados"] == lost_reading + no_protocol
    cleaning_discards = [d for d in stage.log.discards if d.flag == Flag.PROTOCOL_MALFORMED]
    assert no_protocol == len(cleaning_discards)


def test_profile_protocols_plus_recovered(stage):
    assert len(stage.payments) >= PROFILE_UNIQUE_PROTOCOLS + 1_422  # D1: what the lxml recover lost
    assert stage.totals["registros_xml_registro_a_registro"] >= 4_990


def test_requests_are_all_from_known_requesters(stage):
    assert stage.totals["pedidos"] == 8_000
    assert len({q.request_id for q in stage.requests}) == 8_000
    assert stage.totals["pedidos_solicitante_fora_cadastro"] == 0


def test_training_protocol_and_file_match_the_chosen_copy(stage):
    rows = list(csv.DictReader(open(BASE / "treino" / "respostas_treino.csv", encoding="utf-8")))
    single = [r for r in rows if r["protocolo"] and "|" not in r["protocolo"] and r["arquivo"]]
    assert len(single) == 130
    misses = [r["id_pedido"] for r in single
              if r["protocolo"] not in stage.payments or stage.payments[r["protocolo"]].chosen.source.file != r["arquivo"]]
    assert misses == []
