# Fixtures sintéticas

Arquivos pequenos escritos à mão, um por formato e por layout do dicionário. Nada copiado da base do case: fornecedores "Teste", CNPJs com prefixo 00, e-mails `exemplo.example`.

- `xml_mixed.xml`: v1 e v2 no mesmo arquivo, 2ª via nos dois layouts.
- `xml_broken.xml` (D1): `&` sem escape, `<CC>` e `<tipo>` sem fechar e arquivo truncado no meio de um registro.
- `xml_wrong_decl.xml` (D3): declara ISO-8859-1, bytes em UTF-8.
- `txt_semi.txt`: cabeçalho, três pares de campos colados (D4), uma linha com dois delimitadores faltando (descarte), um par colado ambíguo (mantido vazio) e TOTAL.
- `txt_pipe.txt`: campo vazio extra (D5), com e sem CNPJ vazio legítimo, e TOTAL.
- `txt_fixed.txt`: largura fixa com data em branco, valor negativo, linha truncada antes do protocolo (D6) e TOTAL.
- `pedidos/`: `pedidos.csv`, `slack_export.json` e `emails/PED-T003.eml`, com área declarada divergente, solicitante fora do cadastro e horário perto da meia-noite.

O TXT em cp1252 e os XLSX (comprovantes e cadastro) não ficam aqui: são gerados nos testes (`conftest.py`, `test_ingest_txt.py`), para não versionar binário.
