"""Synthetic builders shared by the tests. Nothing here is copied from the case base (AGENTS.md):
names like "Fornecedor Teste Ltda", CNPJs with prefix 00, accounts made up by hand.

  registry()            a Registry with 3 areas, 1 payroll CC, 4 suppliers (one with a one-word base name)
  registry_xlsx(tmp)    the same registry written as centros_de_custo.xlsx
  xlsx_file(tmp_path)   writes a workbook with openpyxl (header on row 3, TOTAL row, a second sheet)
  write_new_header_xlsx a sheet with a header never seen and protocols in the rows ("base nova")
  base_dir(tmp_path)    a tiny data/base_candidato tree: every receipt fixture, the registry and 3 requests
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
import shutil
from pathlib import Path

import openpyxl
import pytest

from receipt_agent.models import CostCenter, Payment, Receipt, Registry, Requester, SourceRef, Supplier

FIX = Path(__file__).parent / "fixtures"

COST_CENTERS = [
    ("CC-TST-01", "Teste um", "Marketing", "não"),
    ("CC-TST-02", "Teste dois", "Jurídico", "não"),
    ("CC-RH-02", "Folha de pagamento", "RH", "sim"),
]
SUPPLIERS = [
    ("Fornecedor Teste Ltda", "00.000.001/0001-00", "CC-TST-01"),
    ("Outro Teste S.A.", "00.000.002/0001-00", "CC-TST-02"),
    ("Teste Comunicação Ltda", "00.000.003/0001-00", "CC-TST-01"),
    ("Unico ME", "00.000.004/0001-00", "CC-TST-02"),
]
REQUESTERS = [
    ("Ana Teste", "ana.teste@exemplo.example", "Marketing", "UTEST01"),
    ("Bruno Teste", "bruno.teste@exemplo.example", "Jurídico", "UTEST02"),
    ("Carla Teste", "carla.teste@exemplo.example", "RH", "UTEST03"),
]


def make_payment(protocol="PAG-2026-000001", date=dt.date(2026, 3, 10), amount="100.00",
                 supplier="Fornecedor Teste Ltda", cost_center="CC-TST-01", vias=(1,), defaulted=False,
                 account="001/0001/12345-6", flags=(), payee=None) -> Payment:
    """A payment as cleaning would group it: one receipt per via, the last via is the chosen file."""
    sup = next((s for s in make_registry().suppliers if s.name == supplier), None)
    receipts = tuple(
        Receipt(protocol=protocol, date=date, amount=Decimal(amount) if amount is not None else None,
                payee_name=payee or supplier or "", cnpj=sup.cnpj if sup else None,
                cost_center=None if defaulted else cost_center, payment_method="PIX", account=account,
                barcode=None, via=via, layout="xml_v1", source=SourceRef(f"via{via}_{protocol}.xml", line=1),
                flags=frozenset(flags))
        for via in vias)
    return Payment(protocol=protocol, receipts=receipts, chosen=receipts[-1], supplier=sup, date=date,
                   amount=Decimal(amount) if amount is not None else None, effective_cost_center=cost_center,
                   cost_center_defaulted=defaulted, flags=frozenset())


def make_registry() -> Registry:
    return Registry(
        cost_centers={c: CostCenter(c, d, a, r == "sim") for c, d, a, r in COST_CENTERS},
        suppliers=tuple(Supplier(n, c.replace(".", "").replace("/", "").replace("-", ""), cc) for n, c, cc in SUPPLIERS),
        requesters=tuple(Requester(*r) for r in REQUESTERS),
    )


@pytest.fixture
def registry() -> Registry:
    return make_registry()


def write_registry_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "centros_de_custo"
    ws.append(["codigo", "descricao", "area_dona", "restrito"])
    for row in COST_CENTERS:
        ws.append(list(row))
    ws = wb.create_sheet("fornecedores")
    ws.append(["razao_social", "cnpj", "centro_custo_padrao"])
    for row in SUPPLIERS:
        ws.append(list(row))
    ws = wb.create_sheet("solicitantes")
    ws.append(["nome", "email", "area", "id_slack"])
    for row in REQUESTERS:
        ws.append(list(row))
    wb.save(path)
    return path


@pytest.fixture
def registry_xlsx(tmp_path) -> Path:
    return write_registry_xlsx(tmp_path / "centros_de_custo.xlsx")


def write_receipts_xlsx(path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Jan-26"
    ws.append(["Relatório de pagamentos - teste"])
    ws.append([])
    ws.append(["Meio de pagamento", "Valor (R$)", "Emissão", "CNPJ/CPF", "C. Custo", "Fornecedor",
               "Dados bancários", "Dt. Pagamento", "ID"])
    ws.append(["Pix", 1234.56, "1ª via", "00.000.001/0001-00", "CC-TST-01", "Fornecedor Teste Ltda",
               "001/0001/12345-6", dt.datetime(2026, 1, 20), "PAG-2026-970001"])
    ws.append(["BOLETO", "R$ 99,90", "2ª via", "00.000.002/ 0001-00", "cctst02", "Outro Teste S.A.",
               "BOL:11112222333344445555", 46042, "PAG-2026-970002"])
    ws.append([None] * 9)
    ws.append(["TOTAL", 1334.46, None, None, None, None, None, None, None])
    ws2 = wb.create_sheet("Jan-26'")
    ws2.append(["protocolo", "data_pgto", "vlr", "razao_social", "cnpj", "cc", "tipo", "destino", "via"])
    ws2.append(["PAG-2026-970003", "21/01/2026", "500,00", "Fornecedor Teste Ltda", "00.000.001/0001-00",
                "CC-TST-01", "ted", "001/0001/12345-6", "1ª via"])
    ws3 = wb.create_sheet("aux")
    ws3.append(["forma", "codigo"])
    ws3.append(["Pix", "PIX"])
    wb.save(path)
    return path


def write_new_header_xlsx(path: Path) -> Path:
    """A sheet whose header uses spellings never seen (only 3 of 9 known), with protocols in the rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Fev-27"
    ws.append(["Código do pagamento", "Data", "Valor bruto", "Credor", "CNPJ", "Centro", "Meio", "Conta", "Via"])
    ws.append(["PAG-2027-000001", "03/02/2027", "100,00", "Fornecedor Teste Ltda", "00.000.001/0001-00",
               "CC-TST-01", "Pix", "001/0001/12345-6", "1"])
    wb.save(path)
    return path



@pytest.fixture
def xlsx_file(tmp_path) -> Path:
    return write_receipts_xlsx(tmp_path / "Pagamentos teste (cópia).xlsx")


@pytest.fixture
def base_dir(tmp_path) -> Path:
    base = tmp_path / "base_candidato"
    (base / "comprovantes" / "xml").mkdir(parents=True)
    (base / "comprovantes" / "txt").mkdir()
    (base / "comprovantes" / "excel").mkdir()
    for f in FIX.glob("xml_*.xml"):
        shutil.copy(f, base / "comprovantes" / "xml" / f.name)
    for f in FIX.glob("txt_*.txt"):
        shutil.copy(f, base / "comprovantes" / "txt" / f.name)
    write_receipts_xlsx(base / "comprovantes" / "excel" / "Pagamentos teste.xlsx")
    write_registry_xlsx(base / "centros_de_custo.xlsx")
    shutil.copytree(FIX / "pedidos", base / "pedidos")
    return base
