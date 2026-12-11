# Fixtures sintéticas

Arquivos pequenos escritos à mão, um por formato e por layout do dicionário. Nada copiado da base do case.

Planejados (build "higienização"):
- `xml_v1.xml`, `xml_v2.xml`, `xml_mixed.xml`, `xml_unclosed_tag.xml` (D1), `xml_wrong_decl.xml` (D3)
- `txt_semi.txt` (com cabeçalho, linha colada D4), `txt_pipe.txt` (campo vazio extra D5), `txt_fixed.txt` (linha truncada D6, TOTAL D7), `txt_cp1252.txt` (D2)
- `pedidos.csv`, `slack_export.json`, `emails/PED-T001.eml`

O XLSX não fica aqui: é gerado em `conftest.py` com openpyxl, para não versionar binário.
