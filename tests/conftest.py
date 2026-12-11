"""Synthetic builders shared by the tests. Nothing here is copied from the case base (AGENTS.md):
names like "Fornecedor Teste Ltda", CNPJs with prefix 00, accounts made up by hand.

Fixtures planned:
  registry()            a Registry with 3 areas, 1 payroll CC, 4 suppliers (one with a one-word base name)
  payment(**over)       a Payment with sensible defaults
  request(text, area)   a Request from a known requester
  xlsx_file(tmp_path)   writes a workbook with openpyxl (header on row 3, TOTAL row, a second sheet)
"""
